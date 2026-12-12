# HotbarShuffle

HotbarShuffle is a Windows overlay app for Minecraft Bedrock Edition. It helps you build walls, floors and paths with a natural texture. After each block that you place, the app selects a random hotbar slot from your mix. You set how common each block is.

Gradient mode changes the mix from layer to layer. For example, a wall can start with Tuff at the bottom and end with Deepslate at the top.

![HotbarShuffle main window](docs/preview.png)

The in-game overlay shows the share of each block above its slot:

![Overlay above the hotbar](docs/overlay.png)

Note: The images come from a test render with a synthetic hotbar, not from a real game session.

## Features

- The app reads your hotbar from the screen and shows the icon of each slot.
- The app learns block names. Type a name one time, and the app knows that block in all slots.
- One click puts a block in the mix or takes it out.
- Each block has a weight from 1 to 100. A higher weight makes the block more common.
- The mix bar shows the real share of each block.
- The app switches the slot after each right-click. It also switches while you hold the button.
- An in-game overlay shows the share of each block and the on/off state.
- A hotkey turns the randomizer on and off (F8 is the default).
- Gradient mode: select a start block, an end block and a height. The app sets the weights for each layer.
- Gradient mode can have middle blocks, a curve and a blend between neighbor blocks.
- Two hotkeys move up and down one layer (F9 and F7 are the defaults).
- A wall preview shows a sample of the gradient. The overlay shows the layer number.
- The app pauses when a menu is open, when you hold a block that is not in the mix, or when Minecraft is not the active window.

## Requirements

- Windows 10 (version 2004 or later) or Windows 11.
- Minecraft Bedrock Edition for Windows, in a window or in full screen (F11).
- Python 3.10 or later. You need Python only to run or build the app from source.

## Install

### Option 1: Use the built app

1. Get `HotbarShuffle.exe` from the "Build Windows app" workflow (Actions tab, Artifacts) or from a release.
2. Put the file in a folder.
3. Double-click `HotbarShuffle.exe`.

Note: Windows SmartScreen can show a warning, because the app has no code signature. Click **More info**, then click **Run anyway**.

### Option 2: Run from source

Open PowerShell in the project folder. Then type these commands:

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\pip install -r requirements.txt
```

```powershell
.venv\Scripts\python -m hotbarshuffle
```

### Option 3: Build the .exe

1. Install Python 3.10 or later from python.org.
2. Double-click `build.bat`.
3. Wait for the message "Done".
4. Find the app in `dist\HotbarShuffle.exe`.

The build script installs the packages, runs the tests and makes one `.exe` file.

## First-time setup

1. Start Minecraft and load a world.
2. Put the blocks for your texture in the hotbar.
3. Start HotbarShuffle.
4. Click **Detect hotbar**.
5. Close all menus in Minecraft if the app tells you to.
6. Do not move the mouse during the countdown and the detection.
7. Wait for the message "Hotbar found". The app presses 1, 9, 5 and 1 to find your hotbar.
8. Go back to HotbarShuffle. The cards show the icons from your hotbar.
9. Optional: Type the name of each block under its icon. The app keeps the names.

Do the detection again when you change the window size or the GUI scale.

## Use the randomizer

1. Click the icon of each block that you want in the mix.
2. Move the faders to set the weights.
3. Look at the **Texture mix** bar. It shows the share of each block.
4. Go to Minecraft.
5. Select a block from the mix.
6. Press **F8** to turn the randomizer on.
7. Place blocks. After each block, the app selects a random block from the mix.
8. Press **F8** to turn the randomizer off.

Tip: Keep tools and other blocks in slots outside the mix. When you hold one of them, the app does not switch.

## Make a gradient

In gradient mode, the mix changes from the bottom of the build to the top. One layer is one row of blocks.

![Gradient mode](docs/gradient.png)

### Set the gradient

1. Click **Gradient** at the top of the window.
2. Click the icon of the block for the bottom of the build. The card shows **START**.
3. Click the icon of the block for the top of the build. The card shows **END**.
4. Set **Height** to the number of layers of the gradient.

You can use more than two blocks. Click the icons in order, from the bottom of the build to the top. The first block is the start block, and the last block is the end block. All other blocks are middle blocks. The app puts all blocks at equal distances along the height.

To remove a block from the gradient, click its icon again. To turn the gradient upside down, click **Reverse**. To remove all blocks, click **Clear gradient**.

### Build with the gradient

1. Go to Minecraft.
2. Select a block from the gradient.
3. Press **F8** to turn the randomizer on.
4. Build the bottom layer.
5. Press **F9** to go up one layer.
6. Build the next layer.
7. Do steps 5 and 6 again until the top of the build.

If you press **F9** by mistake, press **F7** to go down one layer. The overlay shows the layer number next to the hotbar. A bar next to the number shows the colors of all layers and the current layer.

![Overlay in gradient mode](docs/overlay_gradient.png)

The layer keys work only while Minecraft is the active window. The app keeps the current layer when you close it. Before you start a new build, click **Back to layer 1**. You can also click a row in the wall preview, or use the **-** and **+** buttons.

### Shape the gradient

| Control | What it does |
|---|---|
| Curve: Linear | The mix changes by the same amount at each layer. |
| Curve: Smooth (S-curve) | The mix changes slowly near the start and the end, and fast in the middle. |
| Curve: Slow start | The start block stays for more layers. The change is fast near the top. |
| Curve: Slow end | The change is fast near the bottom. The end block stays for more layers. |
| Blend | At 0%, the bottom layer has only the start block. A higher blend mixes more of the neighbor blocks into each layer. At 50%, the bottom layer has 75% start block and 25% of the next block. |

The wall preview shows a random sample wall with the current settings. The white frame shows the current layer. Click **New preview** to see a different random sample.

Tip: You can also use layers in other directions. For a path, press **F9** at the end of each row.

## Settings

| Setting | Default | What it does |
|---|---|---|
| Trigger | Press | The app switches after right-click down, or after right-click up. |
| Delay after click | 45 ms | The time between the click and the switch. The game places the current block in this time. |
| Switch again while you hold the button | On | The app switches again at each repeat interval while you hold right-click. |
| Repeat interval | 200 ms | Set it to the speed at which the game places blocks when you hold right-click. |
| Never pick the same block twice in a row | Off | Mix mode only. Each new block is different from the previous block. The mix bar shows the real shares. Gradient mode ignores this setting, because it makes each two-block layer 50/50. |
| Switch only when the held block is in the mix | On | The app does not switch when you hold a tool or a block outside the mix. In gradient mode, all gradient blocks count as the mix. |
| Skip slots that look empty | On | The app does not select a slot without an item. |
| On/off hotkey | F8 | The key that turns the randomizer on and off. |
| Next layer (gradient) | F9 | The key that moves the gradient up one layer. |
| Previous layer (gradient) | F7 | The key that moves the gradient down one layer. |
| Pick a new block at once when the layer changes | On | After a layer key, the app selects a block for the new layer at once. |
| Hotbar keys | 123456789 | Your Minecraft hotbar key bindings, slot 1 to slot 9. |
| Key hold time | 25 ms | The time between key down and key up. |
| Only when Minecraft is the active window | On | The app does nothing in other windows. |
| Pause while the mouse cursor is visible | On | The app does nothing while a menu or the inventory is open. |
| Show the in-game overlay | On | Shows the tabs above the hotbar and the on/off badge. |
| Read the hotbar icons automatically | On | The app updates the icons while you play. |
| Game window title | Minecraft | The app uses this title to find the game window. |

The app keeps its data in `%APPDATA%\HotbarShuffle`:

- `config.json`: settings, mix, gradient, current layer and hotbar position.
- `library.json`: learned block names.

## How it works

### Hotbar detection

The app presses 1, 9, 5 and 1 and takes a screenshot after each key. Between the screenshots, only the white selection frame moves. The frames of slot 1 and slot 9 are mirror images about the center of the window. The app finds these two frames and calculates the position and size of all slots. This method works at all resolutions, GUI scales and most texture packs. The screenshots with slot 5 and slot 1 make sure that the result is correct.

### Held slot

At detection, the app also learns the look of a selected slot and of a slot without selection. Each time you place a block, the app reads the hotbar area of the screen and finds the held slot. The app also follows your number keys and the mouse wheel.

### Block recognition

The app takes a 16 x 16 sample of each slot icon. When you type a block name, the app keeps the sample under that name. The app compares new icons with the samples and shows the name of the best match. The app does not include Minecraft textures. All samples come from your own screen.

### Switching

A system mouse hook sees each right-click. After the delay, the app selects a slot from the mix. A slot with a higher weight has a higher chance. The app then sends the hotbar key of that slot to the game as a hardware scan code.

### Gradient weights

The gradient blocks have equal distances along the height. At each layer, the app calculates the weight of each block from its distance to that layer. A block has 100% at its own layer. Its weight goes down in a straight line to 0% at the layer of the next block. The curve moves each layer along the gradient before this calculation. The blend makes the range of each block longer, so neighbor blocks overlap more. If a gradient slot is empty, the app gives its share to the other blocks of that layer.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Minecraft: not running" | Start the game. If you use a different game version, set **Game window title** in Settings. |
| Detection fails | Close all menus. Do not move the mouse. Set "Interface opacity" in the Minecraft video settings to 100%. Then try again. If it fails again, use **More > Mark the hotbar by hand**. |
| The app does not switch | Make sure that the randomizer is on (F8). Make sure that you hold a block from the mix. Read the message in the status bar of the app. |
| The status bar says "Paused: the mouse cursor is visible" during play | Clear **Pause while the mouse cursor is visible** in Settings. |
| The game places two blocks of the same type | Make the **Repeat interval** shorter, or set the **Delay after click** to a lower value. |
| The game ignores the key presses | Make sure that the **Hotbar keys** setting agrees with your Minecraft key bindings. Do not run Minecraft as administrator. |
| The overlay is not visible | Use windowed mode or full screen (F11). Turn on **Show the in-game overlay** in Settings. |
| The gradient is at the wrong layer | Press **F7** or **F9** until the overlay shows the correct layer. You can also click the row in the wall preview. |
| A layer key does nothing in the game | Make sure that the app is in gradient mode. Make sure that Minecraft is the active window. If another program uses F7 or F9, select different keys in Settings. |

## Fair play

Note: Many multiplayer servers do not allow macros or input automation. Read the server rules before you use this app on a server. The app reads the screen and sends key presses only. It does not change game files or game memory.

## Privacy

The app does not connect to the internet. It reads only the Minecraft window. It keeps all data on your computer.

## Development

The vision, randomizer and engine logic do not need Windows. The tests use synthetic screenshots of a Bedrock hotbar at many resolutions and GUI scales.

```powershell
.venv\Scripts\pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python -m pytest -q
```

Project layout:

| File | Purpose |
|---|---|
| `hotbarshuffle/vision.py` | Hotbar detection, held-slot reader, icon samples |
| `hotbarshuffle/engine.py` | Mouse and keyboard hooks, switch logic |
| `hotbarshuffle/randomizer.py` | Weighted choice and share calculation |
| `hotbarshuffle/gradient.py` | Gradient weights for each layer |
| `hotbarshuffle/library.py` | Learned block names |
| `hotbarshuffle/winapi.py` | Windows calls: window lookup, focus, cursor, `SendInput` |
| `hotbarshuffle/game.py` | Game window and screen capture |
| `hotbarshuffle/ui/` | Main window, overlay, dialogs |
| `tests/` | Tests and the synthetic screenshot generator |

## Legal

HotbarShuffle is not an official Minecraft product. Mojang and Microsoft did not approve this app and have no association with it.
