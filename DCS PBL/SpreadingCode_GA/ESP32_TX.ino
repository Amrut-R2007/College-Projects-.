/*
 * ======================================================================================
 * Project: DS-CDMA Spreading Code Demonstration over ESP-NOW
 * Node Role: TRANSMITTER (TX)
 * 
 * Features:
 *   - Persistent Code Storage in Flash (Preferences/NVS) - NEVER reverts on reboot!
 *   - Built-in GA Code Pool (Codes #0, #1, #2, #3)
 *   - 2 External Push Buttons (Active LOW with internal INPUT_PULLUP):
 *       * Button 1 (GPIO 18 / D18 -> GND): Transmit CDMA Packet
 *       * Button 2 (GPIO 19 / D19 -> GND): Change Spreading Code (#0 -> #1 -> #2 -> #3)
 *   - Serial Commands: 'SEND', 'AUTO', or send '0', '1', '2', '3' to change code
 *   - Native SH1106 / SSD1306 Clean OLED Display (No static snow)
 *
 * Pin Connections:
 *   - OLED VCC      -> ESP32 3.3V (or 5V if 5V-tolerant module)
 *   - OLED GND      -> ESP32 GND
 *   - OLED SDA      -> ESP32 GPIO 21 (D21)
 *   - OLED SCL      -> ESP32 GPIO 22 (D22)
 *   - Button 1 (TX) -> One leg to GPIO 18 (D18), other leg to GND
 *   - Button 2 (CD) -> One leg to GPIO 19 (D19), other leg to GND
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
#define TX_BTN_PIN   18  // External Button 1: Transmit Packet (GPIO 18 <-> GND)
#define CODE_BTN_PIN 19  // External Button 2: Change Code     (GPIO 19 <-> GND)

// ---------------- ESP-NOW Target Configuration --------------
uint8_t receiverAddress[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

// ---------------- CDMA Data Packet Structure ----------------
typedef struct {
  uint32_t packet_id;      // Sequential packet counter
  uint8_t code_index;      // ID of spreading code used (0, 1, 2, 3...)
  uint8_t code_length;     // Spreading sequence length (e.g. 31 or 63)
  int8_t data_bit;         // Modulated information bit: +1 or -1
  int8_t spread_chips[64]; // Direct-Sequence Spread Chips: s[m] = b * c[m]
  char message[16];        // Human readable status payload
  uint32_t timestamp;      // Millis timestamp
} CDMA_Packet;

CDMA_Packet txPacket;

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
int8_t spreading_code[MAX_CODE_LEN];
int code_length = 31;
int code_index = 0;

// ---------------- Runtime State -----------------------------
uint32_t packets_sent = 0;
String last_status = "IDLE";
bool auto_transmit = false;
unsigned long last_auto_tx = 0;

volatile bool send_cb_pending = false;
volatile bool last_send_success = true;

// ---------------- Debounce State for 2 Buttons --------------
bool last_tx_btn_reading = HIGH;
bool stable_tx_btn_state = HIGH;
unsigned long last_tx_debounce_time = 0;

bool last_code_btn_reading = HIGH;
bool stable_code_btn_state = HIGH;
unsigned long last_code_debounce_time = 0;

const unsigned long DEBOUNCE_DELAY_MS = 40;

// ---------------- Serial Parser Buffer ----------------------
String serialBuffer = "";

// Forward declarations
void updateOLED();
void renderDisplay();
void transmitPacket();
void setCodeByIndex(int idx);
void saveCodeToFlash();
void loadCodeFromFlash();
void processSerialCommand(String cmd);

// ---------------- ESP-NOW Send Callback ---------------------
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
void onDataSent(const wifi_tx_info_t *tx_info, esp_now_send_status_t status) {
#else
void onDataSent(const uint8_t *mac_addr, esp_now_send_status_t status) {
#endif
  last_send_success = (status == ESP_NOW_SEND_SUCCESS);
  send_cb_pending = true; // Handle OLED update safely in loop()
}

void setup() {
  Serial.begin(115200);
  delay(500);

  Serial.println("\n==============================================");
  Serial.println("  ESP32 DS-CDMA TRANSMITTER (TX NODE)");
  Serial.println("==============================================");

  // Configure both external push buttons (Active LOW)
  pinMode(TX_BTN_PIN, INPUT_PULLUP);
  pinMode(CODE_BTN_PIN, INPUT_PULLUP);

  // Initialize I2C with Fast 400kHz clock
  Wire.begin(21, 22);
  Wire.setClock(400000);

  if (display.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDRESS)) {
    display.clearDisplay();
    renderDisplay();
  }

  // Load persistent code from Flash NVS
  loadCodeFromFlash();

  // Initialize Wi-Fi for ESP-NOW
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  Serial.print("[+] Transmitter MAC Address: ");
  Serial.println(WiFi.macAddress());

  if (esp_now_init() != ESP_OK) {
    last_status = "ESP-NOW ERR";
    updateOLED();
    return;
  }

  esp_now_register_send_cb(onDataSent);

  // Register Peer (Broadcast)
  esp_now_peer_info_t peerInfo;
  memset(&peerInfo, 0, sizeof(peerInfo));
  memcpy(peerInfo.peer_addr, receiverAddress, 6);
  peerInfo.channel = 0;
  peerInfo.encrypt = false;
  esp_now_add_peer(&peerInfo);

  last_status = "READY";
  updateOLED();

  Serial.println("[+] Controls:");
  Serial.println("    - Push Button 1 (GPIO 18) -> Transmit CDMA packet");
  Serial.println("    - Push Button 2 (GPIO 19) -> Switch Code (#0 -> #1 -> #2 -> #3)");
  Serial.println("    - Serial Monitor          -> '0'-'3', 'SEND', or 'AUTO'");
}

void loop() {
  // 0. Handle deferred ESP-NOW send callback safely on main loop
  if (send_cb_pending) {
    send_cb_pending = false;
    last_status = last_send_success ? "SENT OK" : "NO ACK";
    updateOLED();
  }

  // 1. Process Serial commands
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

  // 2. External Button 1 (GPIO 18): Transmit Packet on press (HIGH -> LOW)
  bool tx_reading = digitalRead(TX_BTN_PIN);
  if (tx_reading != last_tx_btn_reading) {
    last_tx_debounce_time = millis();
  }
  if ((millis() - last_tx_debounce_time) > DEBOUNCE_DELAY_MS) {
    if (tx_reading != stable_tx_btn_state) {
      stable_tx_btn_state = tx_reading;
      if (stable_tx_btn_state == LOW) {
        Serial.println("[Button 1 - GPIO 18] Transmit pressed -> Sending packet...");
        transmitPacket();
      }
    }
  }
  last_tx_btn_reading = tx_reading;

  // 3. External Button 2 (GPIO 19): Change Spreading Code on press (HIGH -> LOW)
  bool code_reading = digitalRead(CODE_BTN_PIN);
  if (code_reading != last_code_btn_reading) {
    last_code_debounce_time = millis();
  }
  if ((millis() - last_code_debounce_time) > DEBOUNCE_DELAY_MS) {
    if (code_reading != stable_code_btn_state) {
      stable_code_btn_state = code_reading;
      if (stable_code_btn_state == LOW) {
        int next_code = (code_index + 1) % POOL_SIZE;
        Serial.printf("[Button 2 - GPIO 19] Change Code pressed -> Switching to Code #%d\n", next_code);
        setCodeByIndex(next_code);
      }
    }
  }
  last_code_btn_reading = code_reading;

  // 4. Auto-transmit timer
  if (auto_transmit && (millis() - last_auto_tx > 1500)) {
    last_auto_tx = millis();
    transmitPacket();
  }

  delay(5);
}

// ---------------- Set and Persist Code ----------------------
void setCodeByIndex(int idx) {
  if (idx < 0 || idx >= POOL_SIZE) idx = 0;
  code_index = idx;
  code_length = 31;
  memcpy(spreading_code, ga_code_pool[code_index], 31);
  saveCodeToFlash();
  last_status = "CODE #" + String(code_index);
  updateOLED();
}

void saveCodeToFlash() {
  preferences.begin("cdma_tx", false);
  preferences.putInt("idx", code_index);
  preferences.putInt("len", code_length);
  preferences.putBytes("chips", spreading_code, code_length);
  preferences.end();
  Serial.printf("[Flash] Saved Code #%d to Non-Volatile Memory.\n", code_index);
}

void loadCodeFromFlash() {
  preferences.begin("cdma_tx", true);
  if (preferences.isKey("idx")) {
    code_index = preferences.getInt("idx", 0);
    code_length = preferences.getInt("len", 31);
    preferences.getBytes("chips", spreading_code, code_length);
    Serial.printf("[Flash] Restored Code #%d (Len: %d) from Flash Memory.\n", code_index, code_length);
  } else {
    code_index = 0;
    code_length = 31;
    memcpy(spreading_code, ga_code_pool[0], 31);
  }
  preferences.end();
}

// ---------------- Modulate and Transmit Packet --------------
void transmitPacket() {
  last_status = "SENDING...";
  updateOLED();

  int8_t data_bit = 1;
  txPacket.packet_id = ++packets_sent;
  txPacket.code_index = (uint8_t)code_index;
  txPacket.code_length = (uint8_t)code_length;
  txPacket.data_bit = data_bit;
  txPacket.timestamp = millis();
  snprintf(txPacket.message, sizeof(txPacket.message), "MSG #%lu", packets_sent);

  // Spread: s[m] = b * c[m]
  for (int m = 0; m < code_length; m++) {
    txPacket.spread_chips[m] = data_bit * spreading_code[m];
  }

  esp_err_t result = esp_now_send(receiverAddress, (uint8_t *)&txPacket, sizeof(txPacket));
  if (result == ESP_OK) {
    Serial.printf("[TX] Packet #%lu Sent | Code #%d (L=%d) | Bit=%+d\n",
                  txPacket.packet_id, txPacket.code_index, txPacket.code_length, txPacket.data_bit);
  } else {
    last_status = "TX FAIL";
    updateOLED();
  }
}

// ---------------- Serial Protocol Parser --------------------
void processSerialCommand(String cmd) {
  cmd.trim();

  if (cmd == "0" || cmd == "1" || cmd == "2" || cmd == "3") {
    setCodeByIndex(cmd.toInt());
    return;
  }
  if (cmd.equalsIgnoreCase("NEXT") || cmd.equalsIgnoreCase("C")) {
    setCodeByIndex((code_index + 1) % POOL_SIZE);
    return;
  }
  if (cmd.equalsIgnoreCase("SEND") || cmd.equalsIgnoreCase("T")) {
    transmitPacket();
    return;
  }
  if (cmd.equalsIgnoreCase("AUTO") || cmd.equalsIgnoreCase("A")) {
    auto_transmit = !auto_transmit;
    last_status = auto_transmit ? "AUTO ON" : "AUTO OFF";
    updateOLED();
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
        code_index = parsed_idx;
        code_length = parsed_len;

        for (int i = 0; i < code_length; i++) {
          spreading_code[i] = (chip_str.charAt(i) == '1') ? 1 : -1;
        }

        saveCodeToFlash();

        Serial.printf("[TX] Loaded Code #%d (Length: %d)\n", code_index, code_length);
        Serial.printf("ACK:CODE_SET,%d,%d\n", code_index, code_length);

        last_status = "CODE LOADED";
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
  display.setCursor(8, 3);
  display.print("DS-CDMA TRANSMITTER");

  // Body text
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 17);
  display.printf("Code : #%d (Len: %d)", code_index, code_length);

  display.setCursor(0, 27);
  display.print("Mod  : BPSK Spread");

  display.setCursor(0, 37);
  display.print("State: ");
  display.print(last_status);

  display.setCursor(0, 47);
  display.printf("Sent : %lu packets", packets_sent);

  display.drawLine(0, 56, 127, 56, SSD1306_WHITE);
  display.setCursor(0, 57);
  if (auto_transmit) {
    display.print("[AUTO TX] Sending...");
  } else {
    display.print("B1:Send  |  B2:Code");
  }

  renderDisplay();
}
