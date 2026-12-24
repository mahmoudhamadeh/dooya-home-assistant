#pragma once

#include <deque>
#include <string>
#include <vector>

#include "esphome/core/automation.h"
#include "esphome/core/component.h"
#include "esphome/core/helpers.h"
#include "esphome/core/preferences.h"
#include "esphome/components/output/binary_output.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/uart/uart.h"

namespace esphome {
namespace dooya_j3 {

static constexpr size_t MAX_BLINDS = 32;

// One frame waiting to go out on J3 RX.
struct TxItem {
  std::string frame;   // full frame without the trailing NUL, e.g. "!PLKpZ1002?;"
  std::string alias;   // who should answer ("BR1", "000" or a blind alias)
  bool expect_reply;   // hold the line until that alias answers (or timeout)
  bool urgent;         // stop frames: jump the queue and don't wait for a pending reply
  uint8_t retries;     // remaining retries after Enl (no answer) or Ebz (busy)
  bool is_delete;      // the only path allowed to carry '$'
  bool intent{false};  // a user command (move/stop/favorite/save): the newest one per blind wins
};

// Per-blind polling state (not an entity: Home Assistant owns the entities).
struct Blind {
  std::string alias;
  uint32_t next_poll{0};
  uint32_t fast_until{0};
  bool model_requested{false};
  int last_pos{-1};     // HA percent, 100 = open
  std::string op{"idle"};
  std::string last_intent;    // last user command frame sent, e.g. "!VRIc;"
  uint32_t last_intent_at{0};  // 0 = none, or it failed: a repeat press is sent again
  char adjust{0};            // limit adjust mode we put it in: 'o' = top, 'c' = bottom, 0 = none
  uint32_t adjust_entered{0};
  bool adjust_cmd{false};    // we started this limit session (only then are other blinds' polls paused)
  uint32_t save_at{0};       // when a limit save (pEoH/pEcH) went out, 0 = none pending
  bool save_acked{false};    // the motor echoed it (some motors keep showing limit mode for minutes after)
  bool standby{false};       // another controller is in use for it: poll slowly (Home Assistant sets this)
};

// Alias list as stored in flash.
struct AliasStore {
  uint8_t version;
  uint8_t count;
  char aliases[MAX_BLINDS][3];
};

class EventTrigger;

class DooyaJ3 : public Component, public uart::UARTDevice {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::DATA; }

  void set_poll_interval(uint32_t ms) { this->poll_interval_ = ms; }
  void set_standby_poll_interval(uint32_t ms) { this->standby_poll_interval_ = ms; }
  void add_seed_alias(const std::string &alias) { this->seed_aliases_.push_back(alias); }
  void set_version_sensor(text_sensor::TextSensor *s) { this->version_sensor_ = s; }
  void set_last_frame_sensor(text_sensor::TextSensor *s) { this->last_frame_sensor_ = s; }
  void set_pairing_sensor(text_sensor::TextSensor *s) { this->pairing_sensor_ = s; }
  void add_event_trigger(EventTrigger *t) { this->event_triggers_.push_back(t); }
  void set_status_led(output::BinaryOutput *led) { this->status_led_ = led; }

  // Commands from Home Assistant. Position is HA percent: 100 = open, 0 = closed.
  void move(const std::string &alias, int position);
  void open(const std::string &alias) { this->move(alias, 100); }
  void close(const std::string &alias) { this->move(alias, 0); }
  void stop(const std::string &alias);
  void favorite(const std::string &alias);
  void poll(const std::string &alias);
  // Backup route: Home Assistant uses another controller for this blind, so poll it only now and then (enough
  // to know this route still works). Not stored: Home Assistant sends it again after every reconnect.
  void set_standby(const std::string &alias, bool standby);
  void start_pairing(uint32_t duration_ms);
  void stop_pairing();
  bool add_alias(const std::string &alias);
  void delete_blind(const std::string &alias, const std::string &confirm);
  void report_all();  // aliases + radio version + a fresh status read of every blind
  // Limit setup. step: adjust_upper | adjust_lower | step_up | step_down | nudge_up | nudge_down |
  //                    save | save_favorite
  void limit(const std::string &alias, const std::string &step);

  bool is_pairing() const { return this->pairing_until_ != 0; }

 protected:
  void read_uart_();
  void handle_frame_(const std::string &frame);
  void handle_blind_frame_(Blind &b, const std::string &body, int rssi_raw);
  void pump_tx_();
  void run_polls_();
  void run_pairing_();
  void enqueue_(TxItem item);
  void send_command_(const std::string &alias, const std::string &cmd, bool urgent = false);
  // A command that is safe to repeat (same result if the motor got it twice). Retried on Enl/Ebz,
  // and it replaces this blind's earlier commands that have not gone out yet.
  bool send_intent_(const std::string &alias, const std::string &cmd, bool urgent = false);
  void drop_intents_(const std::string &alias);
  void send_query_(const std::string &alias, const std::string &cmd);
  bool has_queued_(const std::string &frame) const;
  void start_fast_poll_(Blind &b, uint32_t ms);
  void emit_(const std::string &type, const std::string &alias, const std::string &json);
  void emit_status_(Blind &b, int flags, float volts, int rssi_dbm, bool have_rssi, const std::string &raw = "");
  void set_pairing_state_(const std::string &state);
  void publish_last_frame_(const std::string &text);
  void update_led_();
  void save_aliases_();
  Blind *find_(const std::string &alias);
  Blind *adjusting_();
  void refuse_(const std::string &alias, const std::string &why);
  void run_nudge_stop_();
  static bool valid_alias_(const std::string &alias);
  static bool is_safe_frame_(const TxItem &item);

  uint32_t poll_interval_{600000};
  uint32_t standby_poll_interval_{3600000};
  std::vector<std::string> seed_aliases_;
  std::vector<Blind> blinds_;
  ESPPreferenceObject pref_;
  std::deque<TxItem> queue_;
  std::string rx_buf_;
  std::string radio_version_;

  bool in_flight_{false};
  TxItem in_flight_item_{};
  uint32_t in_flight_since_{0};
  uint32_t last_tx_{0};
  struct Retry {
    uint32_t at;
    TxItem item;
  };
  std::vector<Retry> retries_;
  // Sent frames that may still get Enl/Ebz. The radio board answers Enl only after its own ~2-4 s of
  // RF tries, so this is tracked per blind and does not hold the line.
  struct Pending {
    uint32_t sent;
    TxItem item;
    std::string busy;  // got Ebz: wait for the echo (busy does not mean lost)
  };
  std::vector<Pending> pending_;
  void track_pending_(const TxItem &item, uint32_t now);
  bool retrying_{false};  // the frame being parsed is an error we will retry: don't report it yet

  std::string nudge_alias_;        // a nudge in adjust mode: o/c then an automatic double stop
  uint32_t nudge_stop_at_{0};
  uint8_t nudge_stops_left_{0};
  bool nudge_wait_echo_{false};    // the stop timer starts when the motor echoes the o/c

  uint32_t boot_at_{0};
  bool version_requested_{false};
  uint32_t pairing_until_{0};
  uint32_t last_pair_tx_{0};
  std::string pairing_state_;
  uint32_t pairing_revert_at_{0};  // show "Ready" again a while after Paired/Timed out

  output::BinaryOutput *status_led_{nullptr};
  bool led_on_{false};
  uint32_t last_activity_{0};      // last J3 frame sent or received (LED flash)

  std::vector<EventTrigger *> event_triggers_;
  text_sensor::TextSensor *version_sensor_{nullptr};
  text_sensor::TextSensor *last_frame_sensor_{nullptr};
  text_sensor::TextSensor *pairing_sensor_{nullptr};
};

// on_event: (type, alias, json data) -> wired to a Home Assistant event in YAML.
class EventTrigger : public Trigger<std::string, std::string, std::string> {
 public:
  explicit EventTrigger(DooyaJ3 *parent) { parent->add_event_trigger(this); }
};

template<typename... Ts> class StartPairingAction : public Action<Ts...>, public Parented<DooyaJ3> {
 public:
  explicit StartPairingAction(DooyaJ3 *parent) : Parented<DooyaJ3>(parent) {}
  void set_duration(uint32_t ms) { this->duration_ = ms; }
  void play(const Ts &...x) override { this->parent_->start_pairing(this->duration_); }

 protected:
  uint32_t duration_{60000};
};

template<typename... Ts> class StopPairingAction : public Action<Ts...>, public Parented<DooyaJ3> {
 public:
  explicit StopPairingAction(DooyaJ3 *parent) : Parented<DooyaJ3>(parent) {}
  void play(const Ts &...x) override { this->parent_->stop_pairing(); }
};

}  // namespace dooya_j3
}  // namespace esphome
