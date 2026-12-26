/*
 * ======================================================================================
 * Project: DS-CDMA Spreading Code Demonstration over ESP-NOW
 * Node Role: RECEIVER (RX)
 * 
 * Features:
 *   - Persistent Code Storage in Flash (Preferences/NVS) - NEVER reverts on reboot!
 *   - Built-in GA Code Pool (Codes #0, #1, #2, #3)
 *   - 1 External Push Button (Active LOW with internal INPUT_PULLUP):
 *       * Button (GPIO 18 / D18 -> GND): Cycle Tuned Code (#0 -> #1 -> #2 -> #3)
 *         Instantly test MATCH vs MAI REJECTION with 1 click!
 *   - Serial Commands: '0', '1', '2', '3' or 'NEXT' to switch tuned code
 *   - Native SH1106 / SSD1306 Clean OLED Display (No static snow)
 *
 * Pin Connections:
 *   - OLED VCC        -> ESP32 3.3V (or 5V if 5V-tolerant module)
 *   - OLED GND        -> ESP32 GND
 *   - OLED SDA        -> ESP32 GPIO 21 (D21)
 *   - OLED SCL        -> ESP32 GPIO 22 (D22)
 *   - Code Button (RX)-> One leg to GPIO 18 (D18), other leg to GND
 * ======================================================================================
 */

#include <WiFi.h>
#include <esp_now.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Preferences.h>

// ---------------- OLED Display Configuration ----------------
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
#define SCREEN_ADDRESS 0x3C

#define IS_SH1106 true // Set TRUE for 1.3" OLEDs (fixes white noise/snow)

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
Preferences preferences;

// ---------------- Push Button Pin Configuration -------------
#define CODE_BTN_PIN 18  // External Button: Change Tuned Code (GPIO 18 <-> GND)

// ---------------- CDMA Data Packet Structure ----------------
typedef struct {
  uint32_t packet_id;      // Sequential packet counter
  uint8_t code_index;      // ID of spreading code used by TX
  uint8_t code_length;     // Spreading sequence length (e.g. 31 or 63)
  int8_t data_bit;         // Modulated information bit: +1 or -1
  int8_t spread_chips[64]; // Direct-Sequence Spread Chips: s[m] = b * c[m]
  char message[16];        // Human readable status payload
  uint32_t timestamp;      // Millis timestamp
} CDMA_Packet;

CDMA_Packet rxPacket;
CDMA_Packet incomingPacketBuffer;
volatile bool new_packet_pending = false;

// ---------------- Built-in GA Spreading Code Pool -----------
#define POOL_SIZE 4
const int8_t ga_code_pool[POOL_SIZE][31] = {
  // Code #0
  { 1,-1, 1,-1,-1, 1, 1, 1,-1,-1, 1,-1, 1,-1,-1,-1,-1, 1,-1,-1, 1, 1,-1, 1,-1, 1, 1, 1, 1, 1,-1},
  // Code #1
  {-1,-1, 1,-1, 1, 1,-1, 1,-1, 1,-1,-1,-1, 1,-1,-1, 1, 1,-1,-1,-1, 1, 1,-1, 1, 1, 1, 1,-1, 1, 1},
  // Code #2
  { 1,-1,-1,-1, 1, 1, 1, 1,-1,-1, 1, 1,-1,-1, 1,-1, 1, 1, 1,-1,-1,-1,-1, 1,-1,-1,-1, 1,-1, 1, 1},
  // Code #3
  {-1, 1,-1,-1,-1,-1, 1, 1, 1, 1, 1, 1,-1,-1,-1, 1,-1,-1, 1, 1,-1, 1, 1, 1, 1, 1,-1,-1,-1,-1, 1}
};

// ---------------- Active Spreading Code Storage -------------
#define MAX_CODE_LEN 64
int8_t local_code[MAX_CODE_LEN];
int local_code_length = 31;
int local_code_index = 0;

// ---------------- Runtime Reception State -------------------
uint32_t packets_received = 0;
String rx_status = "WAITING...";
float last_corr = 0.0;
int last_recovered_bit = 0;
bool last_match_success = false;
unsigned long last_rx_time = 0;

// ---------------- Debounce State for Button -----------------
bool last_code_btn_reading = HIGH;
bool stable_code_btn_state = HIGH;
unsigned long last_code_debounce_time = 0;
const unsigned long DEBOUNCE_DELAY_MS = 40;

// ---------------- Serial Parser Buffer ----------------------
String serialBuffer = "";

// Forward declarations
void updateOLED();
void renderDisplay();
void setTunedCodeByIndex(int idx);
void saveCodeToFlash();
void loadCodeFromFlash();
void processSerialCommand(String cmd);
void handleIncomingPacket(const CDMA_Packet &pkt);

// ---------------- ESP-NOW Receive Callback ------------------
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
void onDataRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
#else
void onDataRecv(const uint8_t *mac_addr, const uint8_t *incomingData, int len) {
#endif
  if (len == sizeof(CDMA_Packet)) {
    memcpy(&incomingPacketBuffer, incomingData, sizeof(CDMA_Packet));
    new_packet_pending = true; // Process safely in loop() so I2C OLED doesn't collide
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);

  Serial.println("\n==============================================");
  Serial.println("  ESP32 DS-CDMA RECEIVER (RX NODE)");
  Serial.println("==============================================");

  // Configure external push button (Active LOW)
  pinMode(CODE_BTN_PIN, INPUT_PULLUP);

  // Initialize I2C with Fast 400kHz clock
  Wire.begin(21, 22);
  Wire.setClock(400000);

  if (display.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDRESS)) {
    display.clearDisplay();
    renderDisplay();
  }

  // Load persistent tuned code from Flash NVS
  loadCodeFromFlash();

  // Initialize Wi-Fi in Station Mode for ESP-NOW
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  Serial.print("[+] Receiver MAC Address: ");
  Serial.println(WiFi.macAddress());

  if (esp_now_init() != ESP_OK) {
    rx_status = "ESP-NOW ERR";
    updateOLED();
    return;
  }

  esp_now_register_recv_cb(onDataRecv);

  rx_status = "WAITING...";
  updateOLED();

  Serial.println("[+] Receiver listening on ESP-NOW.");
  Serial.println("[+] Press Push Button (GPIO 18) to cycle Tuned Code (#0 -> #1 -> #2 -> #3)!");
}

void loop() {
  // 0. Process incoming ESP-NOW packet safely in main loop
  if (new_packet_pending) {
    new_packet_pending = false;
    memcpy(&rxPacket, &incomingPacketBuffer, sizeof(CDMA_Packet));
    handleIncomingPacket(rxPacket);
  }

  // 1. Process Serial input from PC
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (serialBuffer.length() > 0) {
        processSerialCommand(serialBuffer);
        serialBuffer = "";
      }
    } else {
      serialBuffer += c;
    }
  }

  // 2. External Button (GPIO 18): Cycle Tuned Code on press (HIGH -> LOW)
  bool code_reading = digitalRead(CODE_BTN_PIN);
  if (code_reading != last_code_btn_reading) {
    last_code_debounce_time = millis();
  }
  if ((millis() - last_code_debounce_time) > DEBOUNCE_DELAY_MS) {
    if (code_reading != stable_code_btn_state) {
      stable_code_btn_state = code_reading;
      if (stable_code_btn_state == LOW) {
        int next_code = (local_code_index + 1) % POOL_SIZE;
        Serial.printf("[Button - GPIO 18] Change Code pressed -> Tuning Receiver to Code #%d\n", next_code);
        setTunedCodeByIndex(next_code);
      }
    }
  }
  last_code_btn_reading = code_reading;

  // 3. Revert status to WAITING if idle for more than 4 seconds
  if (packets_received > 0 && (millis() - last_rx_time > 4000) && rx_status != "WAITING...") {
    rx_status = "WAITING...";
    updateOLED();
  }

  delay(5);
}

// ---------------- Set and Persist Tuned Code ----------------
void setTunedCodeByIndex(int idx) {
  if (idx < 0 || idx >= POOL_SIZE) idx = 0;
  local_code_index = idx;
  local_code_length = 31;
  memcpy(local_code, ga_code_pool[local_code_index], 31);
  saveCodeToFlash();
  rx_status = "TUNED #" + String(local_code_index);
  updateOLED();
}

void saveCodeToFlash() {
  preferences.begin("cdma_rx", false);
  preferences.putInt("idx", local_code_index);
  preferences.putInt("len", local_code_length);
  preferences.putBytes("chips", local_code, local_code_length);
  preferences.end();
  Serial.printf("[Flash] Saved Tuned Code #%d to Non-Volatile Memory.\n", local_code_index);
}

void loadCodeFromFlash() {
  preferences.begin("cdma_rx", true);
  if (preferences.isKey("idx")) {
    local_code_index = preferences.getInt("idx", 0);
    local_code_length = preferences.getInt("len", 31);
    preferences.getBytes("chips", local_code, local_code_length);
    Serial.printf("[Flash] Restored Tuned Code #%d (Len: %d) from Flash Memory.\n", local_code_index, local_code_length);
  } else {
    local_code_index = 0;
    local_code_length = 31;
    memcpy(local_code, ga_code_pool[0], 31);
  }
  preferences.end();
}

// ---------------- DS-CDMA Despreading and Correlation -------
void handleIncomingPacket(const CDMA_Packet &pkt) {
  packets_received++;
  last_rx_time = millis();

  // Correlation: R = sum(r[m] * c_local[m]) / L
  int32_t inner_product = 0;
  int compare_len = min((int)pkt.code_length, local_code_length);

  for (int m = 0; m < compare_len; m++) {
    inner_product += ((int32_t)pkt.spread_chips[m] * (int32_t)local_code[m]);
  }

  float norm_corr = (float)inner_product / compare_len;
  last_corr = norm_corr;

  // Decision Threshold
  if (fabs(norm_corr) >= 0.50f) {
    last_recovered_bit = (norm_corr > 0.0f) ? 1 : -1;
    last_match_success = true;
    rx_status = "DATA MATCH";
  } else {
    last_recovered_bit = 0;
    last_match_success = false;
    rx_status = "MAI REJECT";
  }

  Serial.println("\n--------------------------------------------------");
  Serial.printf("[RX Event #%lu] Packet ID: %lu | TX Code: #%d | RX Code: #%d\n",
                packets_received, pkt.packet_id, pkt.code_index, local_code_index);
  Serial.printf("  -> Correlation: %+.4f (Raw: %ld/%d)\n", norm_corr, inner_product, compare_len);
  Serial.printf("  -> Bit TX: %+d | Bit Recovered: %+d\n", pkt.data_bit, last_recovered_bit);
  Serial.printf("  -> Decision: %s\n", last_match_success ? "MATCH (Signal Recovered)" : "REJECTED (Interference Suppressed)");
  Serial.println("--------------------------------------------------");

  updateOLED();
}

// ---------------- Serial Protocol Parser --------------------
void processSerialCommand(String cmd) {
  cmd.trim();

  if (cmd == "0" || cmd == "1" || cmd == "2" || cmd == "3") {
    setTunedCodeByIndex(cmd.toInt());
    return;
  }
  if (cmd.equalsIgnoreCase("NEXT") || cmd.equalsIgnoreCase("C")) {
    setTunedCodeByIndex((local_code_index + 1) % POOL_SIZE);
    return;
  }

  // Spreading Code packet from Python: <START,code_idx,code_len,chip_bits,END>
  if (cmd.startsWith("<START,") && cmd.endsWith(",END>")) {
    String content = cmd.substring(7, cmd.length() - 5);
    int comma1 = content.indexOf(',');
    int comma2 = content.indexOf(',', comma1 + 1);

    if (comma1 > 0 && comma2 > comma1) {
      int parsed_idx = content.substring(0, comma1).toInt();
      int parsed_len = content.substring(comma1 + 1, comma2).toInt();
      String chip_str = content.substring(comma2 + 1);

      if (parsed_len > MAX_CODE_LEN) parsed_len = MAX_CODE_LEN;
      if (chip_str.length() >= parsed_len) {
        local_code_index = parsed_idx;
        local_code_length = parsed_len;

        for (int i = 0; i < local_code_length; i++) {
          local_code[i] = (chip_str.charAt(i) == '1') ? 1 : -1;
        }

        saveCodeToFlash();

        Serial.printf("[RX] Loaded Local Code #%d (Len: %d)\n", local_code_index, local_code_length);
        Serial.printf("ACK:CODE_SET,%d,%d\n", local_code_index, local_code_length);

        rx_status = "CODE LOADED";
        updateOLED();
        return;
      }
    }
  }

  Serial.println("[-] Unknown command: " + cmd);
}

// ---------------- Universal OLED Buffer Renderer ------------
void renderDisplay() {
  uint8_t *buf = display.getBuffer();
  uint8_t col_offset = IS_SH1106 ? 2 : 0;

  for (uint8_t page = 0; page < 8; page++) {
    Wire.beginTransmission(SCREEN_ADDRESS);
    Wire.write(0x00);
    Wire.write(0xB0 + page);
    Wire.write(0x00 + (col_offset & 0x0F));
    Wire.write(0x10 + ((col_offset >> 4) & 0x0F));
    Wire.endTransmission();

    for (uint8_t chunk = 0; chunk < 4; chunk++) {
      Wire.beginTransmission(SCREEN_ADDRESS);
      Wire.write(0x40);
      Wire.write(buf + (page * 128) + (chunk * 32), 32);
      Wire.endTransmission();
    }
  }
}

// ---------------- Clean & Crisp OLED Layout -----------------
void updateOLED() {
  display.clearDisplay();

  // Inverted Title Banner
  display.fillRect(0, 0, 128, 13, SSD1306_WHITE);
  display.setTextColor(SSD1306_BLACK, SSD1306_WHITE);
  display.setTextSize(1);
  display.setCursor(18, 3);
  display.print("DS-CDMA RECEIVER");

  // Body text
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 17);
  display.printf("Tuned: Code #%d (L=%d)", local_code_index, local_code_length);

  display.setCursor(0, 27);
  display.print("State: ");
  display.print(rx_status);

  display.setCursor(0, 37);
  if (packets_received == 0) {
    display.print("Corr : -- (Waiting)");
  } else {
    display.printf("Corr : %+.2f [%s]", last_corr, last_match_success ? "MATCH" : "REJECT");
  }

  display.setCursor(0, 47);
  if (packets_received == 0) {
    display.print("Bit  : Awaiting Pkt");
  } else {
    if (last_match_success) {
      display.printf("Bit  : [%+d] OK", last_recovered_bit);
    } else {
      display.print("Bit  : [MAI REJECT]");
    }
  }

  display.drawLine(0, 56, 127, 56, SSD1306_WHITE);
  display.setCursor(0, 57);
  display.printf("Rx:%lu | BTN:Code", packets_received);

  renderDisplay();
}
