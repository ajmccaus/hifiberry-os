# audio-os

audio-os is a music-player operating system for a Raspberry Pi 4 (2 GB) with the official 7-inch touchscreen and a HiFiBerry Amp2 amplifier board. You flash it to an SD card, plug in speakers, and control playback from the touchscreen or from a phone or computer on your network.

**This is a test image.** Automated checks passed, but the touchscreen and amplifier still need testing on a real Pi. See the [hardware test checklist](docs/device-test.md) if you want to help test it.

## Start here

You need the hardware listed above, speakers, an SD card, a card reader and a computer. For the simplest setup, use an Ethernet cable. You can skip the developer instructions and leave remote login off.

### 1. Get the image

1. Open [Downloads on GitHub](https://github.com/ajmccaus/hifiberry-os/releases). Choose the newest release whose name starts with `audio-os build-`. Skip `dev`, which changes during development.
2. Expand **Assets**. Download the file ending in `.img.xz` and its matching `.img.xz.sha256` file. The two **Source code** downloads cannot be written to the card.
3. Put both files in an empty folder. Open the checksum file in a text editor. Its first long string is the expected fingerprint of the image.

<details>
<summary>Check the download on Windows, macOS or Linux</summary>

Open a terminal in that folder. On Windows, right-click the folder and choose **Open in Terminal**.

- **Windows PowerShell** run `Get-FileHash *.img.xz | Format-List Hash`.
- **macOS** run `shasum -a 256 *.img.xz`.
- **Linux** run `sha256sum *.img.xz`.

Compare all 64 characters with the fingerprint in the checksum file. Uppercase and lowercase letters are equivalent. If they differ, stop and download both files again.

</details>

### 2. Write the SD card

**Writing the image erases the selected card.** Save any files you need first. Disconnect other removable drives to avoid choosing one by mistake.

1. Open [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and choose Raspberry Pi 4.
2. Choose **Use custom** and select the `.img.xz` file. Leave it compressed.
3. Select the SD card by its size. Skip Imager customization and let writing and verification finish.
4. For Ethernet, go straight to step 3 below. For Wi-Fi, [edit the card before powering on](#settings-you-can-change-before-first-boot).

### 3. Start the player

1. With the power off, insert the card and connect the screen, Amp2, speakers and Ethernet cable if using one.
2. Power on. Leave the Pi connected to power while it expands the storage and detects the amplifier. It may restart once or show **Connecting...**.
3. When the player appears, check the volume before starting music. The intended starting level is 20%.
4. On a phone or computer connected to the same home network, open [hifiberry.local](http://hifiberry.local/). If the name does not work, use the address shown under **System** on the touchscreen.

## Settings you can change before first boot

**Edit only the copy on your SD card.** Keep your Wi-Fi password, login files, backups and used card images private. Never upload them with a support request.

Reinsert the written card in your computer. Open the small drive containing `config.txt`. If the computer offers to format another partition, cancel. Use a plain text editor and keep each filename unchanged.

- **Wi-Fi** Open `network-config`. Remove the leading `# ` from the lines starting at `network:` through the password line. Keep the remaining spaces. Replace the sample country code, network name and password. Save before the first startup.
- **Screen rotation** Open `audio-os.conf`. Change `SCREEN_ROTATE=0` to use 90, 180 or 270 degrees if needed. This takes effect at the next startup.
- **Remote login (optional)** Leave `user-data` alone unless you need SSH for testing. The [test checklist](docs/device-test.md#2-flash) explains how to add a public key. Never copy a private key to the card.

Eject the card safely. Wi-Fi and remote login settings apply only on the first startup.

## What you get

- Sources: Spotify Connect, AirPlay, Bluetooth and internet radio (stations searched through radio-browser.info and saved as favorites).
- The interface runs on the touchscreen and in any browser on your network, with the same look on both.
- Sources, Radio, Screen (brightness and screen-off timeout; shown only when the Pi has a controllable backlight) and System (name, model, sound card, address, software version, Advanced settings, and a Power menu with Restart and Shut down). Tapping the player bar at the bottom opens Now Playing.
- HiFiBerry's own interface stays available at `/services`, linked from the System screen as "Advanced settings".
- The screen dims after a period without touch and wakes on touch or when playback starts.

## Security model

**Use the player on a trusted home network.** Anyone on that network can control playback. The web interface uses unencrypted HTTP. Use a unique player password and keep the player off the public internet. Do not forward router ports to it.

- No account has a password: `root`, `pi`, `player`, `kiosk` and `audio-os` are all locked.
- SSH is off by default. It is only enabled if you add a user and `enable_ssh: true` in `user-data`, and then it accepts keys only, with no root login.
- A firewall (nftables) drops all inbound traffic except what the player needs: ping and IPv6 essentials, DHCP, mDNS (the `.local` names), ports 80, 22, 5000 and 7000, UDP 319-320, and ports 32768-60999 (AirPlay and Spotify Connect negotiate ports there).
- The audio controller, MPD and the PipeWire API listen on the loopback address only; nginx on port 80 is the single web entry point.
- Our services run as their own unprivileged users: `audio-os` for the helper, `kiosk` for the display, `player` for the audio user services. The helper may only restart the screen daemon (`touch-timeout`), send it a wake signal, and reboot or power off, enforced by a polkit rule.
- Everyday actions (play, volume, radio favorites, screen settings) need no password. Risky actions (restart and shut down from a browser, changes in HiFiBerry's settings) are refused until a password is set, which the interface offers on first use, and then need a login. The touchscreen itself is trusted for restart and shut down.
- Debian security updates install automatically around 04:00 and the device never reboots by itself for them.

## Known gaps

- No update button in the interface. Updating means flashing a newer image (or running apt over SSH).
- No Wi-Fi setup in the interface; use `network-config` before first boot.
- Changing the hostname is not offered by the templates.
- Bluetooth may stay discoverable all the time; this is not yet confirmed (see `docs/device-test.md`, section 5, step 6).
- The `touch-timeout` daemon has known limits, listed in `docs/device-test.md`.
- The license of the Metropolis typeface is not confirmed at its source (see Credits).

## Build from source (developers)

CI (`.github/workflows/image.yml`) runs on every push to `master` and `claude/**` branches (except changes that only touch `docs/` or `.md` files), on `v*` tags, and on manual dispatch. The `checks` job runs the shell lint, the helper tests, and the UI typecheck, unit tests and build. The `ui-e2e` job runs the UI browser tests. The `image` job runs after both: it builds the `audio-os` .deb, then the image, then `image/verify.sh`, then publishes. The exact commands are in the [contributor guide](CONTRIBUTING.md#checks).

The image job runs on an arm64 GitHub runner. It downloads the pinned Raspberry Pi OS Lite base image (checking its sha256), provisions it in a chroot, shrinks and compresses it, boot-tests it in a container, and publishes it. A `v*` tag publishes a release named after the tag; a push to `claude/**` updates the prerelease `dev` in place (its notes name the commit that was built); a push to `master` creates a prerelease `build-<date>-<commit>`.

## Repository layout

| Path | Contents |
|---|---|
| `ui/` | The web interface (TypeScript, Vite, Preact) and its tests |
| `helper/` | `audio_os_helper.py`, the device helper (Python standard library) and its tests |
| `os/` | The `audio-os` .deb: files as installed, maintainer scripts, `build-deb.sh` |
| `image/` | `build.sh`, `provision.sh`, `verify.sh` and the boot-partition templates in `image/boot/` |
| `.github/workflows/` | The CI workflow |
| `docs/` | `device-test.md` (the on-device checklist) and `docs/dev/` (developer notes) |

## Credits and licenses

- The audio stack is HiFiBerry's: the NG apt packages from debianrepo.hifiberry.com, including the audio controller (ACR), the configurator, the PipeWire configuration, Spotify Connect, AirPlay and Bluetooth packages. See each package for its license.
- The look of the interface follows Bang & Olufsen's Beocreate 2 client (MIT license, copyright 2017 Bang & Olufsen). Its layout values and symbol icons are reused; no logos or product names are. The notice is in `ui/THIRD-PARTY.md`.
- The Metropolis typeface (Chris Simpson). Its license is recorded as Unlicense from Fontsource metadata and has not been confirmed at the source repository; see `ui/THIRD-PARTY.md`.
- `touch-timeout`, the screen dimmer, is by the repository owner (https://github.com/ajmccaus/touch-timeout), built from a pinned commit.
- This repository is under the MIT license (see `LICENSE`).
