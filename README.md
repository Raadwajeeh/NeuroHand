# NeuroHand

A word game that you control with your hand. A webcam tracks your hand, an on-screen keyboard follows your movement, and making a fist selects a letter. Two players can compete on one computer with two cameras.

## Features

- Real-time hand tracking with MediaPipe; no controller needed
- One player (one camera) or two players (two cameras)
- Learning mode with key hints, and a timed challenge mode
- English and Dutch interface
- Accuracy, score and results screen
- Sound effects and music

## Tech stack

Python, Pygame, OpenCV, MediaPipe, NumPy, pyttsx3

## Requirements

- Python 3.10, 3.11 or 3.12
- A webcam (two webcams for two players) and good lighting
- Developed on Windows; not tested on macOS or Linux

## Getting started

```bash
git clone https://github.com/Raadwajeeh/NeuroHand.git
cd NeuroHand
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`.

On Windows you can also start the game with `run_debug.bat` after the installation. If the game crashes, the error is saved in `crash_log.txt`.

## Controls

| Action | Control |
|---|---|
| Move the cursor | Move your open hand |
| Select a letter or button | Make a fist |
| Show or hide the hand landmarks | `D` |
| Back to the start screen during a game | `Esc` |

## Project structure

```text
NeuroHand/
├── main.py              Entry point and crash screen
├── assets/audio/        Sounds and music
└── src/
    ├── audio/           Audio playback
    ├── core/            Session and screen router
    ├── gameplay/        Word game rules and keyboard layout
    ├── hand/            Hand tracking and smoothing filters
    ├── screens/         Welcome, player choice, camera settings, game and results
    └── ui/              Theme, fonts, widgets, effects and translations
```
