# DCS PBL — GA-Optimized Spreading Code Families for DS-CDMA

This folder contains the complete Python simulation + ESP32/ESP-NOW hardware testbed in **`SpreadingCode_GA/`**.

---

## How to Clone Only `DCS PBL` on Windows (Friend Setup)

> **Important:** Another folder in this repository (`Smart Sort : ...`) contains a colon `:` in its name, which Windows does not allow in file paths. Use **sparse checkout** below so Git downloads **only `DCS PBL`** cleanly without errors:

```powershell
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/Amrut-R2007/College-Projects-..git
cd College-Projects-.
git sparse-checkout init --cone
git sparse-checkout set "DCS PBL"
git -c core.protectNTFS=false checkout main
cd "DCS PBL\SpreadingCode_GA"
```

### Quick Setup After Cloning
1. Install Python packages:
   ```powershell
   py -m pip install -r requirements.txt
   ```
2. Run the GA + CDMA simulation (optional, results are already included in `Results/`):
   ```powershell
   py main.py
   ```
3. Run the 1-click ESP32 hardware demo controller (make sure Arduino Serial Monitor is closed):
   ```powershell
   py connect_and_demo.py
   ```
   *(Or double-click `run_connect.bat`.)*
4. Read **`VIDEO_AND_CONNECTION_GUIDE.md`** for the exact pin connections and video shooting steps.
