# DSBFilter
<img width="1280" height="640" alt="cover" src="https://github.com/user-attachments/assets/49294b4b-e66d-4bab-a809-488a2e652fe0" />

**DSBFilter** is a Windows utility that reads a Sony DualShock 4 (PS4) controller over USB, selectively blocks supported buttons, and forwards the remaining input to a virtual Xbox 360 controller.

It includes a dark GUI, live controller visualization, individual button toggles, connection refresh, and HidHide-assisted recovery.

## Features

- Direct USB HID input from supported DualShock 4 controllers.
- Individually block or re-enable supported buttons.
- Forward unblocked input to a virtual Xbox 360 controller using ViGEmBus.
- Live controller preview:
  - **Red:** pressed and forwarded.
  - **Amber:** pressed but blocked.
- **Disable all** and **Enable all** controls.
- Refresh the controller connection.
- Select and save a custom HidHideCLI.exe path.
- Attempt to recover a hidden Sony controller through HidHide when it is not detected.

## Requirements

- Windows 10 or Windows 11.
- Sony DualShock 4 connected over **USB** (supported PIDs: `054C:05C4` and `054C:09CC`).
- Python 3.9+ recommended.
- ViGEmBus driver.
- HidHide for the optional device-hiding and recovery workflow.
- Python packages: `hidapi` and `vgamepad`.

> **Note:** This implementation supports USB input, not Bluetooth. Close other controller remappers while testing to avoid input conflicts.

## Installation

### 1. Install drivers

Install the ViGEmBus driver to enable creation of the virtual Xbox 360 controller. Install HidHide if you want to hide the physical controller from games. Restart Windows if requested by either installer.

### 2. Clone the repository

```powershell
git clone https://github.com/mrmohex/DSBFilter.git
cd DSBFilter
```

Alternatively, download the repository ZIP and extract it.

### 3. Install Python dependencies

```powershell
py -m pip install --upgrade pip
py -m pip install hidapi vgamepad
```

### 4. Launch

Connect the controller using a data-capable USB cable, then run:

```powershell
py controller_button_filter.py
```

The application automatically attempts to detect the DualShock 4.

## Usage

1. Connect the DualShock 4 to the PC over USB.
2. Launch DSBFilter and check the **Controller** status.
3. If the controller is not detected, check the cable and click **Refresh**.
4. In **Buttons**, select the buttons you want to block. Selected/amber buttons are blocked; unselected buttons are forwarded.
5. Click **Start filtering** to create the virtual Xbox 360 controller and begin forwarding input.
6. Verify the virtual controller works before configuring games to use it.
7. Click **Stop safely** before closing the app or changing the controller setup.

Use **Disable all** to block all supported buttons, or **Enable all** to restore them.

### Button mapping

| DualShock 4 | Virtual Xbox 360 |
|---|---|
| Cross | A |
| Circle | B |
| Square | X |
| Triangle | Y |
| L1 / R1 | Left / Right Shoulder |
| L2 / R2 | Left / Right Trigger |
| Options | Start |
| L3 / R3 | Left / Right Stick Click |
| Share | No virtual Xbox mapping |

The D-pad and both analog sticks are forwarded. The D-pad does not currently have individual block toggles. Share appears in the GUI but has no corresponding virtual Xbox mapping in the current implementation.

## HidHide setup (optional)

HidHide can prevent games from detecting both the physical DS4 and the virtual Xbox controller, which may otherwise cause duplicate input.

1. First run DSBFilter and verify that the virtual Xbox controller works **without hiding the physical controller**.
2. Open the HidHide Configuration Client.
3. Add the executable that runs DSBFilter to the HidHide **Applications** allow-list:
   - When running from source, add the Python interpreter used to launch the script. Find it with:
     `py -c "import sys; print(sys.executable)"`
   - For a packaged build, add `controller_button_filter.exe`.
4. Enable device hiding and select the Sony DualShock 4 in HidHide's device list.
5. Restart DSBFilter if needed. The allowed DSBFilter process should still be able to read the physical controller, while games should see the virtual Xbox controller.
6. If DSBFilter cannot find a controller hidden by HidHide, click **Refresh**. The recovery routine registers the current Python executable, temporarily unhides detected Sony devices, reconnects, and hides them again.

If recovery fails, use **Browse...** in the HidHide location section to select `HidHideCLI.exe`, not `HidHideClient.exe`. The selected path is saved at:

```text
%USERPROFILE%\.ps4_button_filter_hidhide.txt
```

Default expected location:

```text
C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe
```

HidHide operations may require elevated permissions depending on your Windows configuration. If recovery fails, check the CLI path, application allow-list, and permissions.

## Build a standalone executable

The repository includes a PyInstaller spec file. Install PyInstaller and build with:

```powershell
py -m pip install pyinstaller
py -m PyInstaller --clean --noconfirm controller_button_filter.spec
```

The executable will be created at:

```text
dist\controller_button_filter.exe
```

If HidHide is enabled, add this executable to its Applications allow-list. The packaged application does not install or bundle the ViGEmBus or HidHide drivers; install those separately.

## Troubleshooting

| Issue | Suggested action |
|---|---|
| Controller not found | Check the USB data cable, reconnect the controller, and click **Refresh**. |
| Controller disconnects | Reconnect it and click **Refresh**. If hidden by HidHide, check the CLI path and allow-list. |
| Virtual Xbox controller is not created | Verify ViGEmBus is installed correctly, then restart Windows and retry. |
| Game detects duplicate controllers | After verifying virtual input, configure HidHide to hide the physical DS4 while allowing DSBFilter. |
| HidHide recovery fails | Select the correct `HidHideCLI.exe` and check required permissions. |
| No input or conflicting input | Close other remappers/controller tools and test with DSBFilter alone. |

## Safety notes

- Verify the virtual controller before enabling HidHide device hiding.
- Use **Stop safely** before disconnecting the controller or closing the application.
- Do not hide the physical controller from DSBFilter itself; the DSBFilter process must be allowed to access it.
- DSBFilter changes input routing on your PC; it does not modify controller firmware.

## Project structure

```text
DSBFilter/
├── controller_button_filter.py
├── controller_button_filter.spec
├── controller.ico
├── build/
└── dist/
```

## License

No license file is currently present in this repository. Unless a license is added, the source remains subject to default copyright rules. Contact the repository owner before redistributing or reusing it.
