#include "dooya_j3.h"

#include <algorithm>
#include <cstdlib>
#include <cmath>
#include <cstdio>
#include <cstring>

#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#ifdef USE_WIFI
#include "esphome/components/wifi/wifi_component.h"
#endif
#ifdef USE_API
#include "esphome/components/api/api_server.h"
#endif

namespace esphome {
namespace dooya_j3 {

static const char *const TAG = "dooya_j3";

static constexpr uint32_t MIN_GAP_MS = 250;         // between any two frames we send
static constexpr uint32_t REPLY_TIMEOUT_MS = 2500;  // how long a query holds the line
// Enl comes only after the radio board's own RF tries (captures: median ~2.5 s, up to ~4 s after the send),
// so the radio already waited: resend almost at once. Ebz (busy) gets a short pause, as the Dooya doc asks.
static constexpr uint32_t ENL_RETRY_MS = 200;
static constexpr uint32_t EBZ_RETRY_MS = 500;
static constexpr uint32_t PENDING_MS = 8000;        // a late Enl/Ebz still belongs to the frame we sent
// Bench (VRI, 2026-12-01): the same command twice in a row (Close, Close 0.4 s later) reached the motor
// twice and it did not move at all. So a repeat press of the command that is already running is ignored.
static constexpr uint32_t REPEAT_MS = 10000;
static constexpr uint32_t REPEAT_STOP_MS = 2000;
static constexpr uint8_t INTENT_RETRIES = 2;        // user commands: up to 3 tries in all
static constexpr uint32_t PAIR_REPEAT_MS = 3000;    // `!000&;` cadence while pairing
static constexpr uint32_t VERSION_DELAY_MS = 2000;  // first frame after boot
static constexpr uint32_t FAST_POLL_MS = 5000;      // while a blind moves (like the stock hub)
static constexpr uint32_t MOVE_WATCH_MS = 120000;   // fast-poll window after a command
static constexpr uint8_t FLAG_MOVING = 0x10;        // status b0
static constexpr uint8_t FLAG_LOWER_SET = 0x04;     // status b0: cleared while adjusting the bottom limit
static constexpr uint8_t FLAG_UPPER_SET = 0x08;     // status b0: cleared while adjusting the top limit
static constexpr uint32_t NUDGE_MS = 1200;          // run time of one nudge in adjust mode
static constexpr uint32_t NUDGE_STOP_GAP_MS = 400;  // second stop, in case the first is lost
// The radio board echoes ~1 s late in adjust mode, so the run time is counted from the echo, not the send.
static constexpr uint32_t NUDGE_ECHO_WAIT_MS = 2500;  // no echo by then: stop anyway
static constexpr uint32_t SAVE_SETTLE_MS = 300000;  // honeycomb motors show limit mode up to ~3 min after a save
static constexpr uint8_t STORE_VERSION = 1;
static constexpr size_t MAX_FRAME = 96;
static constexpr uint32_t PAIR_RESULT_SHOW_MS = 20000;  // then back to "Ready"

// ---------- setup / storage ----------

void DooyaJ3::setup() {
  this->boot_at_ = millis();
  this->set_pairing_state_("Ready");
  this->pref_ = global_preferences->make_preference<AliasStore>(fnv1_hash("dooya_j3_aliases"), true);
  AliasStore store{};
  if (this->pref_.load(&store) && store.version == STORE_VERSION && store.count <= MAX_BLINDS) {
    for (uint8_t i = 0; i < store.count; i++)
      this->add_alias(std::string(store.aliases[i], 3));
    ESP_LOGI(TAG, "Loaded %u blinds from flash", (unsigned) this->blinds_.size());
  }
  if (this->blinds_.empty() && !this->seed_aliases_.empty()) {
    for (auto &a : this->seed_aliases_)
      this->add_alias(a);
    ESP_LOGI(TAG, "Seeded %u blinds from YAML", (unsigned) this->blinds_.size());
  }
}

void DooyaJ3::save_aliases_() {
  AliasStore store{};
  store.version = STORE_VERSION;
  store.count = (uint8_t) this->blinds_.size();
  for (size_t i = 0; i < this->blinds_.size() && i < MAX_BLINDS; i++)
    memcpy(store.aliases[i], this->blinds_[i].alias.data(), 3);
  this->pref_.save(&store);
  global_preferences->sync();  // write now: a pairing must survive an immediate power loss
}

bool DooyaJ3::valid_alias_(const std::string &alias) {
  if (alias.size() != 3 || alias == "000" || alias == "BR1")
    return false;
  for (char ch : alias)
    if (!((ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9')))
      return false;
  return true;
}

Blind *DooyaJ3::find_(const std::string &alias) {
  for (auto &b : this->blinds_)
    if (b.alias == alias)
      return &b;
  return nullptr;
}

bool DooyaJ3::add_alias(const std::string &alias) {
  if (!valid_alias_(alias) || this->find_(alias) != nullptr || this->blinds_.size() >= MAX_BLINDS)
    return false;
  Blind b;
  b.alias = alias;
  // Spread the first polls so blinds don't all answer at once.
  b.next_poll = millis() + 3000 + (uint32_t) this->blinds_.size() * 1500;
  this->blinds_.push_back(b);
  return true;
}

void DooyaJ3::dump_config() {
  ESP_LOGCONFIG(TAG, "Dooya J3 radio bridge:");
  ESP_LOGCONFIG(TAG, "  Poll interval: %u s", (unsigned) (this->poll_interval_ / 1000));
  ESP_LOGCONFIG(TAG, "  Blinds: %u", (unsigned) this->blinds_.size());
  for (auto &b : this->blinds_)
    ESP_LOGCONFIG(TAG, "    %s", b.alias.c_str());
}

void DooyaJ3::loop() {
  this->read_uart_();
  uint32_t now = millis();
  if (!this->version_requested_ && now - this->boot_at_ > VERSION_DELAY_MS) {
    this->version_requested_ = true;
    this->enqueue_({"!BR1v?;", "BR1", true, false, 0, false});
  }
  for (auto it = this->pending_.begin(); it != this->pending_.end();) {
    if (now - it->sent <= PENDING_MS) {
      ++it;
      continue;
    }
    if (!it->busy.empty()) {  // Ebz and no echo after it: report it now
      this->emit_("error", it->item.alias, "{\"code\":\"" + it->busy + "\"}");
      Blind *fb = this->find_(it->item.alias);
      if (fb != nullptr && it->item.intent)
        fb->last_intent_at = 0;
    }
    it = this->pending_.erase(it);  // no answer at all: give up
  }
  for (size_t i = 0; i < this->retries_.size();) {
    if ((int32_t) (now - this->retries_[i].at) >= 0) {
      TxItem item = this->retries_[i].item;
      this->retries_.erase(this->retries_.begin() + i);
      ESP_LOGI(TAG, "retry %s (%u left)", item.frame.c_str(), (unsigned) item.retries);
      this->enqueue_(item);
    } else {
      i++;
    }
  }
  if (this->pairing_revert_at_ != 0 && (int32_t) (now - this->pairing_revert_at_) >= 0) {
    this->pairing_revert_at_ = 0;
    if (!this->is_pairing())
      this->set_pairing_state_("Ready");
  }
  this->run_nudge_stop_();
  this->run_pairing_();
  this->run_polls_();
  this->pump_tx_();
  this->update_led_();
}

// Status LED (XIAO user LED):
//   pairing: fast blink   |  no Wi-Fi: 1 Hz blink   |  Wi-Fi but no Home Assistant: double blink
//   J3 traffic: a short flash per frame   |   all good: a 120 ms heartbeat every 3 s
void DooyaJ3::update_led_() {
  if (this->status_led_ == nullptr)
    return;
  uint32_t now = millis();
  bool on;
  bool wifi_ok = true, api_ok = true;
#ifdef USE_WIFI
  wifi_ok = wifi::global_wifi_component != nullptr && wifi::global_wifi_component->is_connected();
#endif
#ifdef USE_API
  api_ok = api::global_api_server != nullptr && api::global_api_server->is_connected();
#endif
  if (this->is_pairing()) {
    on = (now / 150) % 2;
  } else if (!wifi_ok) {
    on = (now / 500) % 2;
  } else if (!api_ok) {
    uint32_t p = now % 2000;
    on = p < 100 || (p >= 250 && p < 350);
  } else if (this->last_activity_ != 0 && now - this->last_activity_ < 60) {
    on = true;
  } else {
    on = (now % 3000) < 120;
  }
  if (on != this->led_on_) {
    this->led_on_ = on;
    if (on)
      this->status_led_->turn_on();
    else
      this->status_led_->turn_off();
  }
}

// ---------- events to Home Assistant ----------

void DooyaJ3::emit_(const std::string &type, const std::string &alias, const std::string &json) {
  ESP_LOGD(TAG, "event %s %s %s", type.c_str(), alias.c_str(), json.c_str());
  for (auto *t : this->event_triggers_)
    t->trigger(type, alias, json);
}

void DooyaJ3::emit_status_(Blind &b, int flags, float volts, int rssi_dbm, bool have_rssi, const std::string &raw) {
  char buf[224];
  const char *adj = b.adjust == 'o' ? "top" : (b.adjust == 'c' ? "bottom" : "");
  int n = snprintf(buf, sizeof(buf), "{\"pos\":%d,\"op\":\"%s\",\"flags\":%d,\"adjust\":\"%s\"", b.last_pos,
                   b.op.c_str(), flags, adj);
  if (!std::isnan(volts))
    n += snprintf(buf + n, sizeof(buf) - n, ",\"volt\":%.2f", volts);
  if (have_rssi)
    n += snprintf(buf + n, sizeof(buf) - n, ",\"rssi\":%d", rssi_dbm);
  // The whole 16-byte status (hex): HA compares it between controllers to tell whether two radio IDs are one motor.
  if (raw.size() == 32 && std::all_of(raw.begin(), raw.end(), [](char ch) { return std::isxdigit((unsigned char) ch); }))
    n += snprintf(buf + n, sizeof(buf) - n, ",\"raw\":\"%s\"", raw.c_str());
  snprintf(buf + n, sizeof(buf) - n, "}");
  this->emit_("status", b.alias, buf);
}

void DooyaJ3::set_pairing_state_(const std::string &state) {
  if (state == this->pairing_state_)
    return;
  this->pairing_state_ = state;
  if (this->pairing_sensor_ != nullptr)
    this->pairing_sensor_->publish_state(state);
  this->emit_("pairing", "", "{\"state\":\"" + state + "\"}");
}

void DooyaJ3::report_all() {
  std::string json = "{\"aliases\":[";
  for (size_t i = 0; i < this->blinds_.size(); i++) {
    if (i)
      json += ",";
    json += "\"" + this->blinds_[i].alias + "\"";
  }
  json += "],\"radio\":\"" + this->radio_version_ + "\"}";
  this->emit_("aliases", "", json);
  for (auto &b : this->blinds_) {
    b.model_requested = false;  // re-send the model too
    b.next_poll = millis();
  }
}

// ---------- commands ----------

void DooyaJ3::move(const std::string &alias, int position) {
  Blind *b = this->find_(alias);
  if (b == nullptr) {
    ESP_LOGW(TAG, "move: %s is not a paired blind", alias.c_str());
    return;
  }
  position = std::max(0, std::min(100, position));
  if (b->adjust) {
    // Adjust mode ignores the old limits, so no open-ended moves: up/down become short nudges.
    if (position == 100 || position == 0)
      this->limit(alias, position == 100 ? "nudge_up" : "nudge_down");
    else
      this->refuse_(alias, "adjusting");
    return;
  }
  bool sent;
  if (position == 100) {
    sent = this->send_intent_(alias, "o");
  } else if (position == 0) {
    sent = this->send_intent_(alias, "c");
  } else {
    char cmd[8];
    snprintf(cmd, sizeof(cmd), "m%03d", 100 - position);  // motor: 0 = open, 100 = closed
    sent = this->send_intent_(alias, cmd);
  }
  if (!sent)
    return;
  if (b->last_pos >= 0 && position != b->last_pos) {
    b->op = position > b->last_pos ? "opening" : "closing";
    this->emit_status_(*b, -1, NAN, 0, false);
  }
  this->start_fast_poll_(*b, MOVE_WATCH_MS);
}

void DooyaJ3::stop(const std::string &alias) {
  Blind *b = this->find_(alias);
  if (b == nullptr)
    return;
  // A stop wins: send_intent_ drops this blind's queued moves and pending retries, so nothing restarts it.
  this->send_intent_(alias, "s", true);
  this->start_fast_poll_(*b, 10000);
}

void DooyaJ3::favorite(const std::string &alias) {
  Blind *b = this->find_(alias);
  if (b == nullptr)
    return;
  if (b->adjust) {
    this->refuse_(alias, "adjusting");
    return;
  }
  this->send_intent_(alias, "f1");
  this->start_fast_poll_(*b, MOVE_WATCH_MS);
}

void DooyaJ3::poll(const std::string &alias) {
  if (this->find_(alias) != nullptr)
    this->send_query_(alias, "pZ1002?");
}

void DooyaJ3::set_standby(const std::string &alias, bool standby) {
  Blind *b = this->find_(alias);
  if (b == nullptr || b->standby == standby)
    return;
  b->standby = standby;
  ESP_LOGI(TAG, "%s: %s", alias.c_str(), standby ? "standby (another controller is in use)" : "in use");
  uint32_t now = millis();
  if (!standby && (int32_t) (b->next_poll - (now + this->poll_interval_)) > 0)
    b->next_poll = now + this->poll_interval_;  // back in use: normal polling from now on
}

void DooyaJ3::delete_blind(const std::string &alias, const std::string &confirm) {
  if (alias != confirm || this->find_(alias) == nullptr) {
    ESP_LOGW(TAG, "delete refused for '%s' (confirm '%s')", alias.c_str(), confirm.c_str());
    this->emit_("error", alias, "{\"code\":\"delete_refused\"}");
    return;
  }
  // Like the stock hub: `!<ID>$;` twice. Handled locally by the radio board; the motor keeps its limits.
  for (int i = 0; i < 2; i++)
    this->enqueue_({"!" + alias + "$;", alias, false, false, 0, true});
  for (auto it = this->blinds_.begin(); it != this->blinds_.end(); ++it) {
    if (it->alias == alias) {
      this->blinds_.erase(it);
      break;
    }
  }
  this->save_aliases_();
  ESP_LOGI(TAG, "Deleted %s", alias.c_str());
  this->emit_("deleted", alias, "{}");
}

// ---------- limits ----------
// Proven on the bench and seen in captures of the stock hub:
//   pEoA / pEcA  enter adjust mode for the top / bottom limit (old limits no longer apply)
//   oA / cA      one small step;  o / c + s  a short run
//   pEoH / pEcH  save the current spot as the top / bottom limit;  pEmH  save it as the favorite
// No "cancel" frame is known: adjust mode ends with a save (or when the motor leaves it by itself).

Blind *DooyaJ3::adjusting_() {
  for (auto &b : this->blinds_)
    if (b.adjust && b.adjust_cmd)
      return &b;
  return nullptr;
}

void DooyaJ3::refuse_(const std::string &alias, const std::string &why) {
  ESP_LOGW(TAG, "%s: refused (%s)", alias.c_str(), why.c_str());
  this->emit_("refused", alias, "{\"reason\":\"" + why + "\"}");
}

void DooyaJ3::limit(const std::string &alias, const std::string &step) {
  Blind *b = this->find_(alias);
  if (b == nullptr) {
    ESP_LOGW(TAG, "limit: %s is not a paired blind", alias.c_str());
    return;
  }
  uint32_t now = millis();
  if (step == "adjust_upper" || step == "adjust_lower") {
    char dir = step == "adjust_upper" ? 'o' : 'c';
    Blind *other = this->adjusting_();
    if (other != nullptr && other != b)
      return this->refuse_(alias, "other_blind_adjusting");
    if (b->adjust && b->adjust != dir)
      return this->refuse_(alias, "save_other_limit_first");
    if (b->op != "idle")
      return this->refuse_(alias, "moving");
    b->adjust = dir;
    b->adjust_entered = now;
    b->adjust_cmd = true;
    this->send_command_(alias, std::string("pE") + dir + "A");
    ESP_LOGI(TAG, "%s: adjusting the %s limit", alias.c_str(), dir == 'o' ? "top" : "bottom");
  } else if (step == "step_up" || step == "step_down") {
    if (!b->adjust)
      return this->refuse_(alias, "not_adjusting");
    this->send_command_(alias, step == "step_up" ? "oA" : "cA", true);
  } else if (step == "nudge_up" || step == "nudge_down") {
    if (!b->adjust)
      return this->refuse_(alias, "not_adjusting");
    if (this->nudge_stops_left_ != 0)
      return this->refuse_(alias, "nudge_running");
    this->send_command_(alias, step == "nudge_up" ? "o" : "c", true);
    this->nudge_alias_ = alias;
    this->nudge_stop_at_ = now + NUDGE_ECHO_WAIT_MS;
    this->nudge_wait_echo_ = true;
    this->nudge_stops_left_ = 2;
  } else if (step == "save") {
    if (!b->adjust)
      return this->refuse_(alias, "not_adjusting");
    this->send_intent_(alias, std::string("pE") + b->adjust + "H");  // saving twice at the same spot is harmless
    ESP_LOGI(TAG, "%s: %s limit save sent", alias.c_str(), b->adjust == 'o' ? "top" : "bottom");
    b->adjust = 0;
    b->adjust_cmd = false;
    b->adjust_entered = now;  // grace period; the motor's echo confirms the save
    b->save_at = now == 0 ? 1 : now;
    b->save_acked = false;
    this->start_fast_poll_(*b, 20000);
    b->next_poll = now + 5000;  // read back after the grace period: confirms (or undoes) the save
  } else if (step == "save_favorite") {
    if (b->adjust)
      return this->refuse_(alias, "save_limit_first");
    if (b->op != "idle")
      return this->refuse_(alias, "moving");
    this->send_intent_(alias, "pEmH");
    ESP_LOGI(TAG, "%s: favorite saved", alias.c_str());
    this->start_fast_poll_(*b, 10000);
  } else {
    return this->refuse_(alias, "unknown_step");
  }
  if (b->adjust)
    b->next_poll = now + 1500;  // read the mode back from the motor
  this->emit_status_(*b, -1, NAN, 0, false);
}

void DooyaJ3::run_nudge_stop_() {
  if (this->nudge_stops_left_ == 0 || (int32_t) (millis() - this->nudge_stop_at_) < 0)
    return;
  this->nudge_wait_echo_ = false;
  this->send_command_(this->nudge_alias_, "s", true);
  this->nudge_stops_left_--;
  this->nudge_stop_at_ = millis() + NUDGE_STOP_GAP_MS;
}

void DooyaJ3::start_fast_poll_(Blind &b, uint32_t ms) {
  uint32_t now = millis();
  b.fast_until = now + ms;
  if (b.fast_until == 0)
    b.fast_until = 1;
  b.next_poll = now + 2500;  // first read once the motor is under way
}

// ---------- receive ----------

void DooyaJ3::read_uart_() {
  uint8_t c;
  while (this->available() && this->read_byte(&c)) {
    if (c == 0x00 || c == '\r' || c == '\n')
      continue;
    if (c == '!') {
      if (!this->rx_buf_.empty())
        ESP_LOGW(TAG, "Dropped partial frame: %s", this->rx_buf_.c_str());
      this->rx_buf_ = "!";
      continue;
    }
    if (this->rx_buf_.empty())
      continue;
    this->rx_buf_.push_back((char) c);
    if (c == ';') {
      std::string frame = this->rx_buf_;
      this->rx_buf_.clear();
      this->handle_frame_(frame);
    } else if (this->rx_buf_.size() > MAX_FRAME) {
      ESP_LOGW(TAG, "Frame too long, dropped");
      this->rx_buf_.clear();
    }
  }
}

void DooyaJ3::handle_frame_(const std::string &frame) {
  this->last_activity_ = millis();
  ESP_LOGD(TAG, "RX %s", frame.c_str());
  this->publish_last_frame_("< " + frame);
  if (frame.size() < 5)
    return;
  std::string inner = frame.substr(1, frame.size() - 2);
  std::string alias = inner.substr(0, 3);
  std::string body = inner.substr(3);
  int rssi_raw = -1;
  size_t rpos = body.rfind(",R");
  if (rpos != std::string::npos) {
    rssi_raw = (int) strtol(body.c_str() + rpos + 2, nullptr, 16);
    body = body.substr(0, rpos);
  }

  if (this->in_flight_ && alias == this->in_flight_item_.alias)
    this->in_flight_ = false;
  this->retrying_ = false;
  for (auto it = this->pending_.begin(); it != this->pending_.end(); ++it) {
    if (it->item.alias != alias)
      continue;
    const std::string &f = it->item.frame;
    std::string cmd = f.substr(4, f.size() - 5);  // "!VRIm050;" -> "m050"
    if (!cmd.empty() && cmd.back() == '?')
      cmd.pop_back();
    bool is_error = !body.empty() && body[0] == 'E';
    if (!is_error && body.rfind(cmd, 0) != 0)
      continue;  // an answer to something else (e.g. a poll while a move is pending)
    if (body == "Ebz" && it->item.intent) {
      // Bench: Ebz was followed by the echo, so the command still went out. Never resend a user command
      // on Ebz (a repeat cancels the motor's move); report it only if no echo comes.
      it->busy = body;
      this->retrying_ = true;
      break;
    }
    TxItem item = it->item;
    this->pending_.erase(it);
    if ((body == "Enl" || body == "Ebz") && item.retries > 0) {
      item.retries--;
      this->retries_.push_back({millis() + (body == "Ebz" ? EBZ_RETRY_MS : ENL_RETRY_MS), item});
      this->retrying_ = true;  // only the final failure is reported to Home Assistant
    } else if (is_error && item.intent) {
      Blind *fb = this->find_(alias);
      if (fb != nullptr)
        fb->last_intent_at = 0;  // it failed: let the next press go out
    }
    break;
  }

  if (this->nudge_wait_echo_ && alias == this->nudge_alias_ && (body == "o" || body == "c")) {
    this->nudge_wait_echo_ = false;
    this->nudge_stop_at_ = millis() + NUDGE_MS;  // the motor has it now: run for NUDGE_MS from here
  }

  if (alias == "BR1") {
    if (!body.empty() && body[0] == 'v') {
      this->radio_version_ = body.substr(1);
      ESP_LOGI(TAG, "Radio board firmware %s", this->radio_version_.c_str());
      if (this->version_sensor_ != nullptr)
        this->version_sensor_->publish_state(this->radio_version_);
    }
    return;
  }

  if (alias == "000") {
    if (body == "Epf" && this->is_pairing())
      this->set_pairing_state_("Waiting for blind...");  // no motor in learn mode yet
    return;
  }

  // Pairing: the radio board answers `!<newalias>A,R..;` when a motor in learn mode joins.
  if (body == "A" && this->is_pairing()) {
    bool added = this->add_alias(alias);
    if (added)
      this->save_aliases_();
    ESP_LOGI(TAG, "PAIRED: %s (%s)", alias.c_str(), added ? "new" : "already known");
    this->stop_pairing();
    this->set_pairing_state_("Paired " + alias);
    this->pairing_revert_at_ = millis() + PAIR_RESULT_SHOW_MS;
    char buf[48];
    snprintf(buf, sizeof(buf), "{\"rssi\":%d}", rssi_raw >= 0 ? rssi_raw / 2 - 134 : 0);
    this->emit_("paired", alias, buf);
    if (Blind *b = this->find_(alias)) {
      b->model_requested = false;
      b->next_poll = millis() + 1500;
    }
    return;
  }

  Blind *b = this->find_(alias);
  if (b == nullptr) {
    ESP_LOGI(TAG, "Frame from %s, which is not a paired blind here: %s", alias.c_str(), body.c_str());
    return;
  }
  this->handle_blind_frame_(*b, body, rssi_raw);
}

static int hex_byte(const std::string &hex, size_t index) {
  if (hex.size() < (index + 1) * 2)
    return -1;
  return (int) strtol(hex.substr(index * 2, 2).c_str(), nullptr, 16);
}

void DooyaJ3::handle_blind_frame_(Blind &b, const std::string &body, int rssi_raw) {
  bool have_rssi = rssi_raw >= 0;
  int dbm = have_rssi ? rssi_raw / 2 - 134 : 0;

  if (body.rfind("pZ1002", 0) == 0) {
    // b0 flags, b2 position (0 open .. 100 closed), b6-b7 battery V*256.
    std::string hex = body.substr(6);
    int b0 = hex_byte(hex, 0), b2 = hex_byte(hex, 2), b6 = hex_byte(hex, 6), b7 = hex_byte(hex, 7);
    if (b0 < 0 || b2 < 0 || b2 > 100)
      return;
    bool moving = (b0 & FLAG_MOVING) != 0;
    // The motor's own flags say which limit mode it is in: follow them (after a short grace period
    // for our own enter/save frames), so a lost or rejected save can't leave us out of step.
    // Exception: after an echoed save, some motors (WM24LEUZ) keep showing limit mode for minutes.
    char motor_adjust = !(b0 & FLAG_UPPER_SET) ? 'o' : (!(b0 & FLAG_LOWER_SET) ? 'c' : 0);
    uint32_t now_ms = millis();
    bool settling = b.save_at != 0 && b.save_acked && now_ms - b.save_at < SAVE_SETTLE_MS;
    if (motor_adjust == 0 && b.save_at != 0) {
      ESP_LOGI(TAG, "%s: limit save confirmed by the motor after %.0f s", b.alias.c_str(),
               (now_ms - b.save_at) / 1000.0f);
      b.save_at = 0;
    }
    if (settling && motor_adjust != 0 && b.adjust == 0) {
      b.next_poll = now_ms + 30000;  // watch it settle
    } else if (!moving && motor_adjust != b.adjust && now_ms - b.adjust_entered > 4000) {
      if (motor_adjust == 0) {
        ESP_LOGW(TAG, "%s: the motor left adjust mode by itself", b.alias.c_str());
      } else {
        bool failed = b.save_at != 0;
        ESP_LOGW(TAG, "%s: the motor is in %s-limit mode%s", b.alias.c_str(), motor_adjust == 'o' ? "top" : "bottom",
                 failed ? (b.save_acked ? " 5 min after the save" : " after a save that got no echo") : "");
        if (failed && !b.save_acked)
          this->emit_("refused", b.alias, "{\"reason\":\"save_not_accepted\"}");
        b.save_at = 0;
      }
      if (motor_adjust == 0 || b.adjust == 0)
        b.adjust_cmd = false;  // found by reading the motor, not started by us
      b.adjust = motor_adjust;
      b.adjust_entered = now_ms;
    }
    // In adjust mode the motor reports b2 = 0 (meaningless): keep the last real position.
    int pos = b.adjust ? b.last_pos : 100 - b2;
    if (moving && b.last_pos >= 0 && pos != b.last_pos)
      b.op = pos > b.last_pos ? "opening" : "closing";
    if (!moving)
      b.op = "idle";
    b.last_pos = pos;
    if (moving) {
      if (b.fast_until == 0)
        this->start_fast_poll_(b, MOVE_WATCH_MS);  // moved by the remote: follow it
    } else {
      b.fast_until = 0;
    }
    // Battery sags while the motor runs, so only report it at rest.
    float volts = (!moving && b6 >= 0 && b7 >= 0) ? ((b6 << 8) | b7) / 256.0f : NAN;
    this->emit_status_(b, b0, volts, dbm, have_rssi, hex);
  } else if (body.size() >= 8 && body[0] == 'r' && body.find('b') != std::string::npos) {
    // Unsolicited arrival report r<pos>b<angle>: the motor has stopped.
    int motor = atoi(body.c_str() + 1);
    if (motor < 0 || motor > 100)
      return;
    b.last_pos = 100 - motor;
    b.op = "idle";
    b.fast_until = 0;
    b.next_poll = millis() + 3000;  // one more read for the at-rest battery value
    this->emit_status_(b, -1, NAN, dbm, have_rssi);
  } else if (body == "pEoH" || body == "pEcH" || body == "pEmH") {
    // Echo of a save: the motor received it.
    const char *what = body[2] == 'o' ? "top" : (body[2] == 'c' ? "bottom" : "favorite");
    if (body[2] != 'm' && b.save_at != 0)
      b.save_acked = true;
    ESP_LOGI(TAG, "%s: %s save acknowledged", b.alias.c_str(), what);
    this->emit_("saved", b.alias, std::string("{\"what\":\"") + what + "\"}");
  } else if (body.rfind("pZ0811", 0) == 0) {
    std::string hex = body.substr(6), model;
    for (size_t i = 0; i + 1 < hex.size(); i += 2) {
      char ch = (char) strtol(hex.substr(i, 2).c_str(), nullptr, 16);
      if (ch >= 0x20 && ch <= 0x7E && ch != '"' && ch != '\\')
        model.push_back(ch);
    }
    this->emit_("model", b.alias, "{\"model\":\"" + model + "\"}");
  } else if (!body.empty() && body[0] == 'E') {
    if (body == "Enc" && (b.adjust || b.adjust_cmd)) {
      ESP_LOGD(TAG, "%s: Enc (normal ack in limit adjust)", b.alias.c_str());
      return;
    }
    ESP_LOGW(TAG, "%s: radio error %s%s", b.alias.c_str(), body.c_str(), this->retrying_ ? " (will retry)" : "");
    if (!this->retrying_)
      this->emit_("error", b.alias, "{\"code\":\"" + body + "\"}");
  }
}

// ---------- transmit ----------

bool DooyaJ3::is_safe_frame_(const TxItem &item) {
  const std::string &frame = item.frame;
  if (frame.size() < 5 || frame.front() != '!' || frame.back() != ';')
    return false;
  for (size_t i = 1; i + 1 < frame.size(); i++) {
    char ch = frame[i];
    if (ch == '*' || ch == ';' || ch == '!' || ch < 0x20 || ch > 0x7E)
      return false;  // never the radio wipe, and keep frames well-formed
    if (ch == '$' && !(item.is_delete && frame.size() == 6 && i == 4 && valid_alias_(item.alias)))
      return false;  // '$' only as the exact delete frame `!<ID>$;`
  }
  return true;
}

void DooyaJ3::send_command_(const std::string &alias, const std::string &cmd, bool urgent) {
  if (!valid_alias_(alias))
    return;
  this->enqueue_({"!" + alias + cmd + ";", alias, false, urgent, 0, false});
}

void DooyaJ3::send_query_(const std::string &alias, const std::string &cmd) {
  if (!valid_alias_(alias))
    return;
  std::string frame = "!" + alias + cmd + ";";
  if (this->has_queued_(frame))
    return;
  this->enqueue_({frame, alias, true, false, 1, false});
}

void DooyaJ3::drop_intents_(const std::string &alias) {
  for (auto it = this->queue_.begin(); it != this->queue_.end();)
    it = (it->intent && it->alias == alias) ? this->queue_.erase(it) : it + 1;
  for (auto it = this->retries_.begin(); it != this->retries_.end();)
    it = (it->item.intent && it->item.alias == alias) ? this->retries_.erase(it) : it + 1;
  for (auto it = this->pending_.begin(); it != this->pending_.end();)
    it = (it->item.intent && it->item.alias == alias) ? this->pending_.erase(it) : it + 1;  // sent: no repeat
}

bool DooyaJ3::send_intent_(const std::string &alias, const std::string &cmd, bool urgent) {
  if (!valid_alias_(alias))
    return false;
  std::string frame = "!" + alias + cmd + ";";
  uint32_t now = millis();
  Blind *b = this->find_(alias);
  if (b != nullptr && b->last_intent_at != 0 && frame == b->last_intent) {
    uint32_t age = now - b->last_intent_at;
    // Stop: ignore only a quick double press. Others: while the echo may still be on its way (3 s),
    // or while the blind still reports moving from it.
    bool running = cmd == "s" ? age < REPEAT_STOP_MS : (age < 3000 || (age < REPEAT_MS && b->op != "idle"));
    if (running) {
      ESP_LOGI(TAG, "%s: %s already sent, repeat press ignored", alias.c_str(), cmd.c_str());
      return false;
    }
  }
  // The newest press wins: a second Open, or a Stop after Open, replaces what has not gone out yet
  // and cancels pending retries, so an old command can never fire after a newer one.
  this->drop_intents_(alias);
  TxItem item{frame, alias, false, urgent, INTENT_RETRIES, false};  // doesn't hold the line
  item.intent = true;
  this->enqueue_(item);
  if (b != nullptr) {
    b->last_intent = frame;
    b->last_intent_at = now == 0 ? 1 : now;
  }
  return true;
}

bool DooyaJ3::has_queued_(const std::string &frame) const {
  for (const auto &it : this->queue_)
    if (it.frame == frame)
      return true;
  return this->in_flight_ && this->in_flight_item_.frame == frame;
}

void DooyaJ3::enqueue_(TxItem item) {
  if (!is_safe_frame_(item)) {
    ESP_LOGE(TAG, "Blocked unsafe frame %s", item.frame.c_str());
    return;
  }
  if (item.urgent)
    this->queue_.push_front(item);
  else
    this->queue_.push_back(item);
}

void DooyaJ3::pump_tx_() {
  uint32_t now = millis();
  if (this->in_flight_ && now - this->in_flight_since_ > REPLY_TIMEOUT_MS) {
    ESP_LOGW(TAG, "No reply to %s", this->in_flight_item_.frame.c_str());
    this->in_flight_ = false;
  }
  if (this->queue_.empty() || now - this->last_tx_ < MIN_GAP_MS)
    return;
  if (this->in_flight_ && !this->queue_.front().urgent)
    return;
  TxItem item = this->queue_.front();
  this->queue_.pop_front();
  this->write_str(item.frame.c_str());
  this->write_byte(0x00);  // the stock hub ends every command with a NUL
  this->last_tx_ = now;
  this->last_activity_ = now;
  ESP_LOGD(TAG, "TX %s", item.frame.c_str());
  this->publish_last_frame_("> " + item.frame);
  if (item.retries > 0)
    this->track_pending_(item, now);
  if (item.expect_reply) {
    this->in_flight_ = true;
    this->in_flight_item_ = item;
    this->in_flight_since_ = now;
  }
}

void DooyaJ3::track_pending_(const TxItem &item, uint32_t now) {
  // One pending frame per blind. A user command is not displaced by a poll.
  for (auto it = this->pending_.begin(); it != this->pending_.end(); ++it) {
    if (it->item.alias != item.alias)
      continue;
    if (it->item.intent && !item.intent && now - it->sent < PENDING_MS)
      return;
    this->pending_.erase(it);
    break;
  }
  this->pending_.push_back({now, item});
}

void DooyaJ3::publish_last_frame_(const std::string &text) {
  if (this->last_frame_sensor_ == nullptr)
    return;
  // Line noise (e.g. a radio board being plugged in) can bring bytes that are not valid UTF-8, and Home
  // Assistant then drops the API message ("Invalid protobuf message"): show only printable ASCII.
  std::string clean = text;
  for (auto &c : clean) {
    if ((unsigned char) c < 0x20 || (unsigned char) c > 0x7E)
      c = '?';
  }
  this->last_frame_sensor_->publish_state(clean);
}

// ---------- polling and pairing ----------

void DooyaJ3::run_polls_() {
  if (this->is_pairing() || this->queue_.size() > 2 || !this->version_requested_)
    return;
  uint32_t now = millis();
  Blind *adj = this->adjusting_();  // limit setup: only that blind is polled, nothing queues behind its stops
  for (auto &b : this->blinds_) {
    if ((int32_t) (now - b.next_poll) < 0 || (adj != nullptr && adj != &b))
      continue;
    bool fast = b.adjust_cmd || (b.fast_until != 0 && (int32_t) (now - b.fast_until) < 0);
    if (!fast)
      b.fast_until = 0;
    b.next_poll = now + (fast ? FAST_POLL_MS : (b.standby ? this->standby_poll_interval_ : this->poll_interval_));
    this->send_query_(b.alias, "pZ1002?");
    if (!b.model_requested) {
      b.model_requested = true;
      this->send_query_(b.alias, "pZ0811?");
    }
    return;  // one per loop pass keeps the line paced
  }
}

void DooyaJ3::start_pairing(uint32_t duration_ms) {
  ESP_LOGI(TAG, "Pairing for %u s: put the blind in learn mode (motor button, or P twice on the remote)",
           (unsigned) (duration_ms / 1000));
  this->pairing_until_ = millis() + duration_ms;
  if (this->pairing_until_ == 0)
    this->pairing_until_ = 1;
  this->last_pair_tx_ = 0;
  this->set_pairing_state_("Pairing...");
}

void DooyaJ3::stop_pairing() {
  if (this->pairing_until_ == 0)
    return;
  this->pairing_until_ = 0;
  ESP_LOGI(TAG, "Pairing stopped");
  if (this->pairing_state_ == "Pairing..." || this->pairing_state_ == "Waiting for blind...")
    this->set_pairing_state_("Ready");
}

void DooyaJ3::run_pairing_() {
  if (!this->is_pairing())
    return;
  uint32_t now = millis();
  if ((int32_t) (now - this->pairing_until_) >= 0) {
    ESP_LOGI(TAG, "Pairing timed out, no blind answered");
    this->pairing_until_ = 0;
    this->set_pairing_state_("Timed out");
    this->pairing_revert_at_ = millis() + PAIR_RESULT_SHOW_MS;
    return;
  }
  if (this->last_pair_tx_ == 0 || now - this->last_pair_tx_ >= PAIR_REPEAT_MS) {
    this->last_pair_tx_ = now;
    this->enqueue_({"!000&;", "000", false, false, 0, false});
  }
}

}  // namespace dooya_j3
}  // namespace esphome
