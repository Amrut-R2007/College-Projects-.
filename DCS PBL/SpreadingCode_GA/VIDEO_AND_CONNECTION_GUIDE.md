# Hardware Connection & Video Shooting Guide (DS-CDMA ESP32 Demo)

> **Quick Reference for Shooting the Demo Video Without Any Hassle**

---

## Part 1: Hardware Connection Checklist (Wire This Before Powering On)

Both ESP32 boards use **internal pull-up resistors**, so **no external resistors are needed**.

### Board 1: Transmitter (`ESP32_TX`)
1. **1.3" I2C OLED:**
   - `VCC` → `3.3V` (or `VIN`/`5V` if your OLED says `3.3V-5V`)
   - `GND` → `GND`
   - `SDA` → **`GPIO 21` (`D21`)**
   - `SCL` → **`GPIO 22` (`D22`)**
2. **Push Button 1 (Send Packet):**
   - Leg 1 → **`GPIO 18` (`D18`)**
   - Leg 2 (opposite/diagonal leg) → **`GND`**
3. **Push Button 2 (Change Code):**
   - Leg 1 → **`GPIO 19` (`D19`)**
   - Leg 2 (opposite/diagonal leg) → **`GND`**

### Board 2: Receiver (`ESP32_RX`)
1. **1.3" I2C OLED:**
   - `VCC` → `3.3V`
   - `GND` → `GND`
   - `SDA` → **`GPIO 21` (`D21`)**
   - `SCL` → **`GPIO 22` (`D22`)**
2. **Push Button (Change Tuned Code):**
   - Leg 1 → **`GPIO 18` (`D18`)**
   - Leg 2 (opposite/diagonal leg) → **`GND`**

---

## Part 2: 1-Click Auto-Connection Script

1. **Close Arduino IDE Serial Monitor** (otherwise Windows blocks the COM port with `Access is denied`).
2. Plug **both ESP32 boards** into the laptop via USB cables.
3. Double-click **`run_connect.bat`** (or run `py connect_and_demo.py` in terminal).
4. The script **automatically detects which COM port is TX and which is RX** and gives you a simple menu:
   - Press **`1`** → Loads **Matched Codes** (`TX = #0`, `RX = #0`)
   - Press **`2`** → Loads **Mismatched Codes** (`TX = #0`, `RX = #1`)
   - Press **`5`** → Opens **Live RX Serial Monitor** on the laptop screen for recording!

---

## Part 3: Step-by-Step Video Shooting Guide (Total ~60–90 Seconds)

### Camera & Lighting Setup Tips (Important!)
- **Record in Landscape (Horizontal)** with phone stabilized or on a stand.
- **Avoid direct overhead room lights** on the OLED glass—tilt the camera slightly (about 20–30°) so there is no white glare on the OLEDs.
- **Keep both OLEDs side-by-side** in the bottom half of the frame, and put **small paper labels** (`TX` and `RX`, plus `SEND` and `CODE` next to the buttons) on the table/breadboard so the viewer immediately knows which is which!
- Tap on the OLED screen on your phone camera to **lock focus and lower exposure slightly**—this makes OLED text look razor-sharp instead of blown out.

### Shot List (Shoot in This Exact Order)

#### Shot 1: Wide Overview (10 seconds)
- **What to show:** Laptop screen running `main.py` / showing `Results/hardware_block_diagram.png`, then pan down to both wired ESP32 boards with OLEDs powered on.
- **What to say:** *"Here is our hardware testbed for GA-optimized DS-CDMA spreading codes. On the PC we generated 4 low-cross-correlation binary codes of length 31 using a Genetic Algorithm, and loaded them onto our ESP32 Transmitter and Receiver communicating via ESP-NOW."*

#### Shot 2: Uploading Codes from PC via Connection Script (15 seconds)
- **What to do:**
  1. Run `run_connect.bat` (`connect_and_demo.py`) on the laptop.
  2. Press **`1`** to load **Code #0** onto both TX and RX.
  3. Show the `[✓] SUCCESS` confirmation on the laptop, then tilt down to show both OLEDs displaying **`Code : #0`** (TX) and **`Tuned: Code #0`** (RX).
- **What to say:** *"Using our Python serial script, both boards automatically connect and receive GA Code #0, which is saved in ESP32 Flash memory."*

#### Shot 3: Close-Up — Matched Code Transmission (`MATCH`) (15–20 seconds)
- **What to show:** Close-up framing of **both OLED screens** side-by-side (and optionally the TX buttons).
- **What to do:**
  1. Press **Button 1 (`GPIO 18` - Send)** on the TX board 2–3 times.
  2. Show TX OLED incrementing `Sent : 1 packets`, `2 packets` with `State: SENT OK`.
  3. Show RX OLED updating immediately to:
     - `State: DATA MATCH`
     - `Corr : +1.00 [MATCH]`
     - `Bit  : [+1] OK`
- **What to say:** *"Since both Transmitter and Receiver use the same spreading code #0, the matched-filter correlator produces a normalized peak correlation of +1.00, successfully recovering the transmitted bit."*

#### Shot 4: Close-Up — Code Switching & Interference Rejection (`MAI REJECT`) (20–25 seconds)
- **What to show:** Close-up of the RX button and both OLEDs.
- **What to do:**
  1. Press the **RX Push Button (`GPIO 18`)** once → RX OLED changes to **`Tuned: Code #1`**.
  2. Now press **Button 1 (`GPIO 18` - Send)** on the TX board 2 times.
  3. Show RX OLED displaying:
     - `State: MAI REJECT`
     - `Corr : +0.06 [REJECT]` (near zero!)
     - `Bit  : [MAI REJECT]`
- **What to say:** *"Now we switch the receiver to Code #1 using its push button while the transmitter still sends on Code #0. Because our Genetic Algorithm minimized the cross-correlation between Code #0 and #1, the correlation drops to +0.06, and the receiver rejects the unwanted user as Multiple-Access Interference."*

#### Shot 5: Live Switch Back to Match (10 seconds — Great Finale!)
- **What to do:**
  1. Press **Button 2 (`GPIO 19` - Change Code)** on the **TX board** once → TX OLED changes to **`Code : #1`**.
  2. Press **Button 1 (`GPIO 18` - Send)** on TX → RX OLED instantly jumps back to **`Corr : +1.00 [MATCH]`** and **`Bit : [+1] OK`**!
- **What to say:** *"Switching the transmitter to Code #1 restores +1.00 correlation and clean data recovery. This proves real-time DS-CDMA code selection and interference suppression on ESP32 hardware."*
