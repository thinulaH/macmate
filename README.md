# MacMate

**MacMate** is your intelligent menu bar companion for macOS. It seamlessly integrates powerful local AI models (via Ollama) directly into your workflow, allowing you to capture screenshots, analyze them with privacy-first LLMs, and generate code solutions in Python, Octave, and more—all without leaving your desktop.

## Features

- **Menu Bar Access**: Conveniently located in your menu bar for quick access.
- **Smart Screenshots**: Take screenshots of your entire screen instantly.
- **AI Analysis**: Analyze captured screenshots using local LLMs via Ollama.
- **Octave Code Generation**: Specifically tailored mode to extract Octave code solutions from images.
- **Privacy Focused**: Uses local models (defaults to `gemma3:4b`), keeping your data on your machine.
- **Clipboard Integration**: Automatically copies generated code or analysis results to your clipboard.

## Prerequisites

1.  **Python 3.8+**: Ensure you have Python installed.
2.  **Ollama**: Download and install [Ollama](https://ollama.com/).
3.  **Local Model**: Pull the default model (or your preferred one):
    ```bash
    ollama pull gemma3:4b
    ```

## Installation

1.  Clone this repository or download the source code.
2.  Create a virtual environment (optional but recommended):
    ```bash
    python -m venv venv
    source venv/bin/activate
    ```
3.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```

## Usage

1.  Start the application:
    ```bash
    python mac_screenshot.py
    ```
2.  Look for the app icon (or text) in your macOS menu bar.

### Menu Options

*   **Take Screenshot**: Captures your current screen and saves it to `~/Documents/Screenshots`.
*   **Analyze with AI**: Takes a screenshot and sends it to the selected Ollama model for general analysis.
*   **Generate Code**: Takes a screenshot of a problem and attempts to generate code in the selected language to solve it, copying the result to your clipboard.
*   **Target Language**: Submenu to select the programming language for code generation (Python, Octave, etc.).
*   **Model**: Submenu to select which local Ollama model to use.
*   **Open Output Folder**: Opens the folder where screenshots are saved.
*   **Reset Status**: Clears any status messages or icons from the menu bar.
*   **Quit**: Exits the application.

## Configuration

*   **Screenshots**: Saved by default to `~/Documents/Screenshots`.
*   **Models**: The app automatically detects models available in your local Ollama instance.

## Troubleshooting

*   **Screen Recording Permission**: On macOS, you must grant the terminal (or the app) permission to record the screen. Go to `System Settings` > `Privacy & Security` > `Screen Recording` and enable permission for your terminal app (e.g., Terminal, iTerm2, VS Code).
