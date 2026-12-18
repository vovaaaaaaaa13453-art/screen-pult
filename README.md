# Screen Pult (Windows LAN alpha)

An iPhone web remote for a Windows desktop player. No native iPhone app and no browser extension. This is a separate alpha, not a feature-complete build of the original personal project.

## Install / try

1. Extract the Windows zip. Run ScreenPultSetup.exe (per-user installation, no administrator requirement) or launch ScreenPult.exe directly. The alpha is unsigned and Windows may show a reputation warning; only continue if you trust the source and verify the checksum.
2. Connect the phone and PC to the same trusted private network. If Windows Firewall prompts, allow access on private networks only. If your router isolates clients or your VPN changes the chosen interface, the QR may not be reachable.
3. The PC app opens the player on the second detected monitor by default (or the only monitor). To pick another display use the PC selector or choose it on the phone and tap ????????? ????? (Move player). The last selected display is stored on the PC and falls back on reconnect if unplugged. Edge or Chrome opens a separate player profile. Scan the QR code in Camera on the iPhone, then open the link in Safari. Optionally add to the Home Screen.
4. Paste an embeddable YouTube link into the remote. It enters the queue and starts the first clip. If autoplay is blocked, click Play on the PC once. Pause, play, +/-10 seconds and next are available. Private, age-restricted, region-restricted and publisher-restricted clips may not play.
5. The QR secret expires when closing the PC app. A new session requires scanning the new QR. The code is effectively a password: never share a screenshot of it.

No port forwarding, no automatic firewall rule, no Windows autostart, and no remote access over the internet, Google credentials, user feeds, scraping or downloading. Uses the official YouTube IFrame Player API. This LAN alpha uses HTTP and is not for untrusted/shared Wi-Fi. Don't forward port 8849 or open it on a public firewall profile. A stable trusted HTTPS pairing scheme, real-device tests, signing, persistence and update/uninstall polish are required before commercial release.

## Optional Windows VPN control

The remote can connect or disconnect an existing Windows built-in VPN profile for the current Windows user. On the PC, click ????? VPN-??????? (Find VPN profiles), then choose the profile from the list. The phone then displays VPN status and buttons. Only a paired phone can issue an on/off request. No VPN credentials are collected or saved by Screen Pult, and the app never connects on its own. Configure or update credentials in Windows Settings first. External apps (including DedVPN), administrator-only profiles, WireGuard/OpenVPN standalone apps and VPN installation are out of scope. Changing the VPN can temporarily disrupt local access depending on that profile's policy. This is only your existing network setup; the app does not bypass content restrictions.

## Build and verify

- Windows x64, Python 3.12 with Tk included, PowerShell.
- python -m venv .venv
- .\.venv\Scripts\python.exe -m pip install -r requirements.txt
- .\.venv\Scripts\python.exe app.py --test
- .\.venv\Scripts\python.exe -m PyInstaller --clean --console --onefile --name ScreenPult app.py
- Build the self-contained installer: .\.venv\Scripts\python.exe -m PyInstaller --console --onefile --name ScreenPultSetup --add-data "dist\ScreenPult.exe;." setup_windows.py
- Launch dist\ScreenPult.exe --test from a terminal for the binary self-check.
- To uninstall close the app, then run Uninstall.ps1 from the zip using PowerShell. It removes the program and shortcut. The separate browser profile in LocalAppData\ScreenPult can be deleted manually.

Not affiliated with YouTube or Google. Player: https://developers.google.com/youtube/iframe_api_reference
