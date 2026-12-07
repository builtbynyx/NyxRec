# NyxRec

An open-source screen recording application for Windows 10 and 11, built under the BuiltByNyx brand. NyxRec provides a simple, lightweight way to capture your screen, individual windows, or custom regions with support for multiple monitors, system audio, and microphone recording. Powered by FFmpeg for efficient video capture and encoding, NyxRec delivers high-quality MP4 recordings through a clean, minimal interface.

## Features

- **Multiple Recording Modes**: Record your entire screen, a specific application window, or a custom region selected by dragging.
- **Multi-Monitor Support**: Capture screens across multiple monitor setups.
- **FFmpeg Integration**: Uses FFmpeg for screen capture and video encoding, keeping application overhead low.
- **Frame Rate Selection**: Choose between 15, 24, 30, or 60 FPS depending on your recording needs.
- **Quality Presets**: Select your preferred recording quality to balance file size and video clarity.
- **System Audio Recording**: Automatically captures audio from your default playback device.
- **Microphone Support**: Optionally include microphone audio alongside system audio.
- **Pause & Resume**: Pause and resume recordings without creating separate video files.
- **Floating Recording Controls**: A compact floating toolbar displays recording status and elapsed time.
- **Clean Recordings**: The floating toolbar stays hidden from the captured video.
- **Global Hotkeys**: Control recordings without opening the main application:
  - `F9` - Start or stop recording
  - `F10` - Pause or resume recording
- **MP4 Export**: Automatically saves recordings in MP4 format.
- **Minimal Interface**: Dark-themed interface featuring the BuiltByNyx branding and NyxRec recording indicator.
- **Lightweight**: Designed to minimize unnecessary application overhead while recording.

## Requirements

- **Windows 10/11** (supported operating systems)
- **FFmpeg** (required for screen capture and encoding)
- **Microphone** (optional, for microphone audio recording)
- **Multiple Monitors** (optional, for multi-monitor recording)

## Installation

### From GitHub Releases (Recommended)

Download the latest release from the [Releases](https://github.com/builtbynyx/NyxRec/releases) page.

Follow the included installation instructions and ensure FFmpeg is available if it is not bundled with the application.

### Build from Source

```bash
# Clone the repository
git clone https://github.com/builtbynyx/NyxRec.git
cd NyxRec

# Restore dependencies
dotnet restore

# Build the project
dotnet build

# Run the application
dotnet run

# Publish a release build
dotnet publish -c Release -r win-x64 --self-contained true
```

## Usage

Launch NyxRec and select the recording mode you want to use.

1. **Choose Recording Mode** - Select full screen, window, or custom region recording.
2. **Configure Recording Settings** - Choose your frame rate and quality preset.
3. **Configure Audio** - System audio is captured automatically, with an option to enable microphone recording.
4. **Start Recording** - Begin recording using the application or press `F9`.
5. **Control Recording** - Use the floating toolbar or keyboard shortcuts to pause and resume.
6. **Stop Recording** - Press `F9` again or use the stop control.
7. **Access Your Recording** - Your finished recording is saved as an MP4 file.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `F9` | Start / Stop Recording |
| `F10` | Pause / Resume Recording |

## Recording Modes

NyxRec supports three different recording modes:

- **Full Screen**: Captures an entire display.
- **Window Recording**: Captures a selected application window.
- **Region Recording**: Allows you to drag and select a custom area of your screen.

## Audio Recording

NyxRec supports both system audio and microphone input.

- **System Audio**: Automatically records audio from your default playback device.
- **Microphone**: Can be enabled to record your voice alongside system audio.
- **Combined Audio**: Both sources can be included in the same recording.

## Performance

NyxRec uses FFmpeg to handle screen capture and video encoding rather than relying entirely on application-level processing.

This helps keep the application's own CPU overhead low while recording. Actual resource usage depends on the selected frame rate, recording quality, resolution, and encoding settings.

## Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/amazing-feature`).
3. Commit your changes (`git commit -m 'Add amazing feature'`).
4. Push to the branch (`git push origin feature/amazing-feature`).
5. Open a Pull Request.

### Development Guidelines

- Follow the existing code style and project architecture.
- Keep recording and encoding functionality modular.
- Ensure recording resources are properly released.
- Handle FFmpeg errors and unexpected recording interruptions.
- Test different recording modes and monitor configurations.
- Update documentation when adding new features.

## Building

```bash
# Restore dependencies
dotnet restore

# Debug build
dotnet build

# Release build
dotnet build -c Release

# Run the application
dotnet run

# Publish self-contained executable
dotnet publish -c Release -r win-x64 --self-contained true
```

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
- [ ] Automatic FFmpeg detection and setup improvements

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Built with the BuiltByNyx open-source project ecosystem.
- Powered by [FFmpeg](https://ffmpeg.org/) for video capture and encoding.
- Built for [Windows 10 and 11](https://www.microsoft.com/windows).

## Support

If you encounter any issues, bugs, or have suggestions, please open an issue on [GitHub](https://github.com/builtbynyx/NyxRec/issues).
