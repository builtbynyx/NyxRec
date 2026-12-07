# NyxRec

An open-source screen recording application for Windows 10 and 11, built with Python under the BuiltByNyx brand. NyxRec provides a simple and lightweight way to capture your screen, individual application windows, or custom regions. With FFmpeg-powered recording and encoding, multiple audio options, and a clean dark interface, NyxRec makes screen recording straightforward without unnecessary complexity.

## Features

- **Multiple Recording Modes**: Record your entire screen, a specific application window, or a custom region selected by dragging.
- **Multi-Monitor Support**: Capture content across multiple monitor configurations.
- **FFmpeg Integration**: Uses FFmpeg for screen capture and video encoding.
- **Frame Rate Selection**: Choose between 15, 24, 30, or 60 FPS.
- **Quality Presets**: Select recording quality to balance video clarity and file size.
- **System Audio Recording**: Automatically captures audio from your default playback device.
- **Microphone Support**: Optionally include microphone audio alongside system audio.
- **Pause & Resume**: Pause and resume recordings without creating separate video files.
- **Floating Recording Controls**: A compact floating toolbar displays recording status and elapsed time.
- **Clean Recordings**: The floating toolbar stays hidden from the captured video.
- **Global Hotkeys**: Control recordings without opening the main application:
  - `F9` - Start or stop recording
  - `F10` - Pause or resume recording
- **MP4 Export**: Automatically saves completed recordings in MP4 format.
- **Minimal Interface**: Dark-themed interface featuring BuiltByNyx branding and the NyxRec recording indicator.
- **Lightweight**: Designed to minimize unnecessary application overhead while recording.

## Requirements

- **Windows 10/11** (supported operating systems)
- **Python** (required when running from source)
- **FFmpeg** (required for video capture and encoding)
- **Microphone** (optional, for microphone audio recording)

## Installation

### From GitHub Releases (Recommended)

Download the latest prebuilt version from the [Releases](https://github.com/builtbynyx/NyxRec/releases) page.

Extract the downloaded files and launch NyxRec.

### Run from Source

```bash
# Clone the repository
git clone https://github.com/builtbynyx/NyxRec.git
cd NyxRec

# Install dependencies
pip install -r requirements.txt

# Launch NyxRec
python nyxrec.py
```

### Using the Batch Files

NyxRec includes batch files to simplify launching and building.

- **run.bat** - Launches NyxRec.
- **build.bat** - Builds the standalone Windows application.

Simply double-click the appropriate batch file to execute it.

## Usage

Launch NyxRec using `run.bat` or the Python entry point.

1. **Choose Recording Mode** - Select full screen, window, or custom region recording.
2. **Configure Recording Settings** - Choose your desired frame rate and quality preset.
3. **Configure Audio** - System audio is captured automatically, with an option to enable microphone recording.
4. **Start Recording** - Begin recording through the application or press `F9`.
5. **Control Recording** - Use the floating toolbar or keyboard shortcuts to pause and resume.
6. **Stop Recording** - Press `F9` again or use the stop control.
7. **Access Your Recording** - Your completed recording is saved as an MP4 file.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `F9` | Start / Stop Recording |
| `F10` | Pause / Resume Recording |

## Recording Modes

NyxRec supports three recording modes:

- **Full Screen**: Captures an entire display.
- **Window Recording**: Captures a selected application window.
- **Region Recording**: Allows you to drag and select a custom area of your screen.

## Audio Recording

NyxRec supports system audio and optional microphone input.

- **System Audio**: Automatically records audio from your default playback device.
- **Microphone**: Can be enabled to record your voice alongside system audio.
- **Combined Audio**: Both audio sources can be included in the same recording.

## Building

NyxRec uses PyInstaller to package the Python application into a standalone Windows executable.

### Build Using build.bat

The easiest way to build NyxRec is to run:

```bash
build.bat
```

### Build Using PyInstaller

The project includes a `NyxRec.spec` file containing the PyInstaller build configuration.

```bash
# Install dependencies
pip install -r requirements.txt

# Build the application
pyinstaller NyxRec.spec
```

The generated application will be placed in the PyInstaller output directory.

## Project Structure

```text
NyxRec/
├── build.bat          # Application build script
├── run.bat            # Application launch script
├── nyxrec.py          # Main application
├── logo_data.py       # Logo and branding resources
├── NyxRec.spec        # PyInstaller configuration
├── requirements.txt   # Python dependencies
├── icon.ico           # Windows application icon
├── icon.png           # Application icon image
├── LICENSE            # MIT License
└── README.md          # Project documentation
```

## Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/amazing-feature`).
3. Commit your changes (`git commit -m 'Add amazing feature'`).
4. Push to the branch (`git push origin feature/amazing-feature`).
5. Open a Pull Request.

### Development Guidelines

- Follow the existing Python code style.
- Keep recording and encoding functionality organized.
- Ensure recording resources are properly released.
- Handle FFmpeg errors and unexpected recording interruptions.
- Test different recording modes and monitor configurations.
- Update documentation when adding new features.

## Roadmap

Potential future improvements:

- [ ] Custom output directory selection
- [ ] Recording history and video previews
- [ ] Screenshot capture support
- [ ] Custom hotkey configuration
- [ ] More advanced encoding settings
- [ ] Custom audio device selection
- [ ] Webcam recording support
- [ ] Recording countdown timer
- [ ] Additional export formats
- [ ] Additional recording quality presets

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Built under the BuiltByNyx open-source project ecosystem.
- Powered by [FFmpeg](https://ffmpeg.org/) for video capture and encoding.
- Packaged with [PyInstaller](https://pyinstaller.org/).
- Built for [Windows 10 and 11](https://www.microsoft.com/windows).

## Support

If you encounter any issues, bugs, or have suggestions, please open an issue on [GitHub](https://github.com/builtbynyx/NyxRec/issues).
