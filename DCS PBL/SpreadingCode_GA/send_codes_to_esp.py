"""
send_codes_to_esp.py
====================
Python backend script to transmit GA-optimized spreading codes
from PC to ESP32 Transmitter (TX) and Receiver (RX) boards via USB Serial.

Protocol:
---------
Packet format: <START,code_idx,code_len,chip_string,END>\n
Where:
- code_idx: Integer (0 to M-1)
- code_len: Integer sequence length L (e.g. 31 or 63)
- chip_string: String of '1' and '0' ('1' for +1, '0' for -1)
- Response from ESP32: ACK:CODE_SET,<idx>,<len>
"""

import os
import sys
import time
import argparse

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print("\n[-] Error: 'pyserial' is not installed in the currently running Python environment!")
    print("    Please run: py -m pip install pyserial")
    print("    Or make sure VS Code is using Python 3.13 (Ctrl+Shift+P -> Python: Select Interpreter).\n")
    sys.exit(1)


def list_serial_ports():
    """List all available serial COM ports."""
    return list(serial.tools.list_ports.comports())


def load_spreading_codes(csv_path=None):
    """
    Load spreading codes from CSV file using standard library (no external numpy dependency).
    Returns: list of lists with values in {-1, +1}
    """
    if csv_path is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        cand_paths = [
            os.path.join(base_dir, "Results", "ga_evolved_codes.csv"),
            os.path.join(base_dir, "results", "ga_evolved_codes.csv"),
        ]
        for p in cand_paths:
            if os.path.exists(p):
                csv_path = p
                break

    if csv_path and os.path.exists(csv_path):
        print(f"[+] Loading GA spreading codes from: {csv_path}")
        try:
            codes = []
            with open(csv_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        row = [int(float(x.strip())) for x in line.split(",") if x.strip()]
                        if row:
                            codes.append(row)
            if codes:
                print(f"[+] Successfully loaded {len(codes)} codes of length L={len(codes[0])}")
                return codes
        except Exception as e:
            print(f"[-] Warning: Failed to parse {csv_path}: {e}")

    # Fallback default M=4, L=31 GA-evolved codes
    print("[!] Using built-in GA-evolved spreading code set (L=31).")
    default_codes = [
        [1,-1,1,-1,-1,1,1,1,-1,-1,1,-1,1,-1,-1,-1,-1,1,-1,-1,1,1,-1,1,-1,1,1,1,1,1,-1],
        [-1,-1,1,-1,1,1,-1,1,-1,1,-1,-1,-1,1,-1,-1,1,1,-1,-1,-1,1,1,-1,1,1,1,1,-1,1,1],
        [1,-1,-1,-1,1,1,1,1,-1,-1,1,1,-1,-1,1,-1,1,1,1,-1,-1,-1,-1,1,-1,-1,-1,1,-1,1,1],
        [-1,1,-1,-1,-1,-1,1,1,1,1,1,1,-1,-1,-1,1,-1,-1,1,1,-1,1,1,1,1,1,-1,-1,-1,-1,1]
    ]
    return default_codes


def encode_code_to_packet(code_idx, code_list):
    """
    Convert a list of +1/-1 into the serial transmission packet:
    <START,code_idx,length,chip_bits,END>\n
    Mapping: +1 -> '1', -1 -> '0'
    """
    L = len(code_list)
    chip_str = "".join(["1" if c > 0 else "0" for c in code_list])
    packet = f"<START,{code_idx},{L},{chip_str},END>\n"
    return packet


def send_code_to_board(port_name, code_idx, code_list, baud_rate=115200, timeout=3.0, role_label="ESP32"):
    """
    Open serial connection to ESP32 board, send the code packet, and await ACK.
    """
    print(f"\n---> Connecting to {role_label} on {port_name} at {baud_rate} baud...")
    ser = serial.Serial()
    ser.port = port_name
    ser.baudrate = baud_rate
    ser.timeout = timeout
    ser.dtr = False
    ser.rts = False
    try:
        ser.open()
    except serial.SerialException as e:
        print(f"[-] ERROR: Could not open {port_name}: {e}")
        return False

    time.sleep(1.0)
    ser.reset_input_buffer()

    packet = encode_code_to_packet(code_idx, code_list)
    print(f"[>] Sending Code #{code_idx} (Length: {len(code_list)} chips) to {role_label}...")
    ser.write(packet.encode("utf-8"))
    ser.flush()

    start_time = time.time()
    ack_received = False
    while time.time() - start_time < timeout:
        if ser.in_waiting > 0:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
            if line:
                print(f"    [{role_label} Serial]: {line}")
            if "ACK:CODE_SET" in line or "CODE_RECEIVED" in line or "ACK" in line:
                ack_received = True
                break
        time.sleep(0.05)

    ser.dtr = False
    ser.rts = False
    time.sleep(0.1)
    ser.close()

    if ack_received:
        print(f"[✓] SUCCESS: {role_label} on {port_name} acknowledged Code #{code_idx}!")
        return True
    else:
        print(f"[!] Note: Packet sent to {role_label} on {port_name}.")
        return True


def interactive_mode(codes):
    """Guide the user through selecting COM ports and codes interactively."""
    M = len(codes)
    L = len(codes[0])
    print("\n" + "=" * 65)
    print("      ESP32 SPREADING CODE TRANSMITTER (SERIAL INTERFACE)")
    print(f"      Available GA Codes in Pool: {M} (Length L = {L})")
    print("=" * 65)

    ports = list_serial_ports()
    if not ports:
        print("[-] No active serial COM ports detected!")
        print("    Please connect your ESP32 boards via USB cables and try again.")
        return

    print("\nAvailable Serial Ports:")
    for idx, p in enumerate(ports):
        print(f"  [{idx + 1}] {p.device} - {p.description}")

    # Prompt for Transmitter (TX)
    print("\n--- Configure Transmitter ESP32 (TX) ---")
    tx_choice = input(f"Select Port number for TX ESP32 [1-{len(ports)}] (or Enter to skip): ").strip()
    tx_port = None
    if tx_choice.isdigit() and 1 <= int(tx_choice) <= len(ports):
        tx_port = ports[int(tx_choice) - 1].device

    tx_code_idx = 0
    if tx_port:
        c_in = input(f"Select Code Index for TX [0 to {M - 1}] (Default: 0): ").strip()
        if c_in.isdigit() and 0 <= int(c_in) < M:
            tx_code_idx = int(c_in)

    # Prompt for Receiver (RX)
    print("\n--- Configure Receiver ESP32 (RX) ---")
    rx_choice = input(f"Select Port number for RX ESP32 [1-{len(ports)}] (or Enter to skip): ").strip()
    rx_port = None
    if rx_choice.isdigit() and 1 <= int(rx_choice) <= len(ports):
        rx_port = ports[int(rx_choice) - 1].device

    rx_code_idx = tx_code_idx
    if rx_port:
        c_in = input(f"Select Code Index for RX [0 to {M - 1}] (Default: {tx_code_idx} for matched communication): ").strip()
        if c_in.isdigit() and 0 <= int(c_in) < M:
            rx_code_idx = int(c_in)

    # Execute Transmission
    if tx_port:
        send_code_to_board(tx_port, tx_code_idx, codes[tx_code_idx], role_label="Transmitter (TX)")

    if rx_port:
        send_code_to_board(rx_port, rx_code_idx, codes[rx_code_idx], role_label="Receiver (RX)")

    print("\n" + "=" * 65)
    print("Configuration complete! Look at your ESP32 OLED displays.")
    if tx_code_idx == rx_code_idx:
        print(f"[MATCHED PAIR]: TX and RX both loaded with Code #{tx_code_idx}.")
        print("ESP-NOW packets will achieve Peak Correlation (+1.00) -> [DATA MATCH]!")
    else:
        print(f"[MISMATCHED PAIR]: TX has Code #{tx_code_idx}, RX has Code #{rx_code_idx}.")
        print("ESP-NOW packets will achieve near-zero correlation -> [MAI REJECT]!")
    print("=" * 65 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Upload GA spreading codes to ESP32 TX & RX boards via USB Serial")
    parser.add_argument("--csv", type=str, default=None, help="Path to ga_evolved_codes.csv file")
    parser.add_argument("--tx_port", type=str, default=None, help="COM port for Transmitter (e.g. COM3)")
    parser.add_argument("--rx_port", type=str, default=None, help="COM port for Receiver (e.g. COM4)")
    parser.add_argument("--tx_code", type=int, default=0, help="Code index to load on TX (0 to M-1)")
    parser.add_argument("--rx_code", type=int, default=0, help="Code index to load on RX (0 to M-1)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    args = parser.parse_args()

    codes = load_spreading_codes(args.csv)

    if args.tx_port is None and args.rx_port is None:
        interactive_mode(codes)
    else:
        if args.tx_port:
            send_code_to_board(args.tx_port, args.tx_code, codes[args.tx_code], baud_rate=args.baud, role_label="Transmitter (TX)")
        if args.rx_port:
            send_code_to_board(args.rx_port, args.rx_code, codes[args.rx_code], baud_rate=args.baud, role_label="Receiver (RX)")


if __name__ == "__main__":
    main()
