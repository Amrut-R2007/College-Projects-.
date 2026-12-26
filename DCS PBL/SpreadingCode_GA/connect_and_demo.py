"""
connect_and_demo.py
===================
Hassle-free auto-connection and live demo controller for the
GA-Optimized DS-CDMA ESP32 Hardware Setup.

Features:
1. Automatically scans USB Serial ports and identifies which board is TX and which is RX.
2. One-key presets for shooting the hardware demo video:
   - [1] Matched Code Demo (TX = Code #0, RX = Code #0 -> Corr = +1.00 MATCH)
   - [2] Mismatched / MAI Rejection Demo (TX = Code #0, RX = Code #1 -> MAI REJECT)
   - [3] Custom Code Selection (choose any code 0..3 for TX & RX)
   - [4] Send a Test Packet from PC to TX (same as pressing Button 1 on TX)
   - [5] Live Receiver Serial Monitor (view correlation & recovered bits on PC)
"""

import os
import sys
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print("\n[-] Error: 'pyserial' is not installed.")
    print("    Run: py -m pip install pyserial\n")
    sys.exit(1)

from send_codes_to_esp import load_spreading_codes, encode_code_to_packet, send_code_to_board


def open_port_no_reset(port_name, baud=115200, timeout=2.5):
    """Open serial port with DTR/RTS kept low to avoid unwanted ESP32 resets."""
    ser = serial.Serial()
    ser.port = port_name
    ser.baudrate = baud
    ser.timeout = timeout
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def auto_detect_boards(codes):
    """
    Scan available COM ports and auto-identify TX and RX ESP32 boards
    by probing with Code #0 and reading the '[TX]' or '[RX]' response.
    """
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        print("\n[-] No COM ports found! Please plug in both ESP32 USB cables.")
        return None, None

    print("\n[*] Scanning USB Serial ports...")
    for p in ports:
        print(f"    Found: {p.device} ({p.description})")

    tx_port = None
    rx_port = None
    probe_packet = encode_code_to_packet(0, codes[0]).encode("utf-8")

    for p in ports:
        # Skip obvious Bluetooth virtual COM ports
        desc_lower = (p.description or "").lower()
        if "bluetooth" in desc_lower:
            continue

        print(f"[*] Probing {p.device}...", end=" ", flush=True)
        try:
            ser = open_port_no_reset(p.device, baud=115200, timeout=2.0)
            time.sleep(0.8)
            ser.reset_input_buffer()
            ser.write(probe_packet)
            ser.flush()

            role = None
            t0 = time.time()
            while time.time() - t0 < 2.5:
                if ser.in_waiting > 0:
                    line = ser.readline().decode("utf-8", errors="ignore").strip()
                    if "[TX]" in line:
                        role = "TX"
                        break
                    elif "[RX]" in line:
                        role = "RX"
                        break
                time.sleep(0.05)

            ser.dtr = False
            ser.rts = False
            ser.close()

            if role == "TX":
                print("Identified as TRANSMITTER (TX)!")
                tx_port = p.device
            elif role == "RX":
                print("Identified as RECEIVER (RX)!")
                rx_port = p.device
            else:
                print("No TX/RX response (may not be flashed with DS-CDMA code).")

        except serial.SerialException as e:
            print(f"BUSY / Access Denied! (Close Arduino Serial Monitor on {p.device})")
            if "PermissionError" in str(e) or "Access is denied" in str(e):
                print(f"    -> TIP: Close Arduino IDE Serial Monitor for {p.device} and try again.")

    return tx_port, rx_port


def send_trigger_to_tx(tx_port):
    """Send 'SEND' command over Serial to trigger a CDMA packet from TX."""
    if not tx_port:
        print("[-] TX port not connected.")
        return
    try:
        ser = open_port_no_reset(tx_port, baud=115200, timeout=2.0)
        time.sleep(0.3)
        ser.reset_input_buffer()
        ser.write(b"SEND\n")
        ser.flush()
        t0 = time.time()
        while time.time() - t0 < 1.5:
            if ser.in_waiting > 0:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    print(f"    [TX]: {line}")
            time.sleep(0.05)
        ser.close()
    except serial.SerialException as e:
        print(f"[-] Could not trigger TX on {tx_port}: {e}")


def live_rx_monitor(rx_port):
    """Stream live RX serial output to terminal for video recording."""
    if not rx_port:
        print("[-] RX port not connected.")
        return
    print("\n" + "=" * 65)
    print(f"  LIVE RECEIVER MONITOR ({rx_port}) — Press Ctrl+C to return to menu")
    print("  (Now press Button 1 on TX GPIO 18 to see packets arrive live!)")
    print("=" * 65)
    try:
        ser = open_port_no_reset(rx_port, baud=115200, timeout=0.5)
        while True:
            if ser.in_waiting > 0:
                line = ser.readline().decode("utf-8", errors="ignore").rstrip()
                if line:
                    print(line)
            time.sleep(0.02)
    except KeyboardInterrupt:
        print("\n[*] Exited live monitor.")
    except serial.SerialException as e:
        print(f"[-] Serial error on {rx_port}: {e}")
    finally:
        try:
            ser.close()
        except Exception:
            pass


def main():
    print("\n" + "=" * 65)
    print("   DS-CDMA ESP32 AUTO-CONNECT & DEMO CONTROLLER")
    print("=" * 65)

    codes = load_spreading_codes()
    M = len(codes)

    tx_port, rx_port = auto_detect_boards(codes)

    if not tx_port and not rx_port:
        print("\n[!] Could not detect TX/RX boards automatically.")
        print("    Check USB cables and ensure Arduino Serial Monitor is CLOSED.")
        return

    print("\n" + "-" * 65)
    print(f"  CONNECTED HARDWARE:")
    print(f"    Transmitter (TX) : {tx_port if tx_port else 'NOT FOUND'}")
    print(f"    Receiver    (RX) : {rx_port if rx_port else 'NOT FOUND'}")
    print("-" * 65)

    while True:
        print("\nSelect Demo Action:")
        print("  [1] Load MATCHED Pair      (TX = Code #0, RX = Code #0 -> Corr = +1.00)")
        print("  [2] Load MISMATCHED Pair   (TX = Code #0, RX = Code #1 -> MAI REJECT)")
        print("  [3] Choose Custom Codes    (Pick 0..3 for TX & RX)")
        print("  [4] Trigger 1 Packet       (Remote-press TX Transmit)")
        print("  [5] Live RX Serial Monitor (Show correlation output for video)")
        print("  [6] Re-scan COM Ports")
        print("  [0] Exit")

        choice = input("\nEnter choice [0-6]: ").strip()

        if choice == "1":
            if tx_port:
                send_code_to_board(tx_port, 0, codes[0], role_label="Transmitter (TX)")
            if rx_port:
                send_code_to_board(rx_port, 0, codes[0], role_label="Receiver (RX)")
            print("\n[READY FOR SHOT] Press Button 1 (GPIO 18) on TX -> RX shows [MATCH] (+1.00)!")

        elif choice == "2":
            if tx_port:
                send_code_to_board(tx_port, 0, codes[0], role_label="Transmitter (TX)")
            if rx_port:
                send_code_to_board(rx_port, 1, codes[1], role_label="Receiver (RX)")
            print("\n[READY FOR SHOT] Press Button 1 (GPIO 18) on TX -> RX shows [MAI REJECT]!")

        elif choice == "3":
            tx_c = input(f"  Enter TX code index [0-{M-1}]: ").strip()
            rx_c = input(f"  Enter RX code index [0-{M-1}]: ").strip()
            if tx_c.isdigit() and 0 <= int(tx_c) < M and tx_port:
                send_code_to_board(tx_port, int(tx_c), codes[int(tx_c)], role_label="Transmitter (TX)")
            if rx_c.isdigit() and 0 <= int(rx_c) < M and rx_port:
                send_code_to_board(rx_port, int(rx_c), codes[int(rx_c)], role_label="Receiver (RX)")

        elif choice == "4":
            send_trigger_to_tx(tx_port)

        elif choice == "5":
            live_rx_monitor(rx_port)

        elif choice == "6":
            tx_port, rx_port = auto_detect_boards(codes)

        elif choice == "0":
            print("Exiting. Your ESP32 boards have saved their codes in Flash!")
            break
        else:
            print("Invalid choice. Enter 0-6.")


if __name__ == "__main__":
    main()
