<p align="center">
  <img src="docs/hero.jpg" alt="A pair of scissors cutting a glowing rectangle out of a laptop screen, the piece splitting into layers of colour, layout and sound" width="100%">
</p>

<h1 align="center">✂️ REA-Snip</h1>

<p align="center">
  <b>a snipping tool that tells you how the thing was made.</b><br>
  reverse-engineer anything on your screen. one hotkey. free.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/windows-10%20%2F%2011-0E1013?style=flat-square&labelColor=0E1013&color=FF3B2B" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/the%20app-75%20KB-0E1013?style=flat-square&labelColor=0E1013&color=4FD6D2" alt="The app is 75 KB">
  <img src="https://img.shields.io/badge/works%20offline-yes-0E1013?style=flat-square&labelColor=0E1013&color=FF3B2B" alt="Works offline">
  <img src="https://img.shields.io/badge/license-MIT-0E1013?style=flat-square&labelColor=0E1013&color=4FD6D2" alt="MIT license">
</p>

---

you know when you see something and go *"wait. how did they do that?"*

so you screenshot it. and the screenshot sits in a folder with 900 other screenshots. and you never find out.

yeah. i got tired of that.

a screenshot gives you **a picture of the thing**. REA-Snip gives you **the thing**: the exact colors, the layout, the fonts, the motion, the prompt, the code, what's good about it and what's mid.

press `Ctrl+Alt+S`. drag a box. pick a number. that's it. that's the whole workflow.

## it's exactly what it looks like

<p align="center">
  <img src="docs/hud-preview.png" alt="The REA-Snip result window: measured colors, a design breakdown and CSS tokens ready to copy" width="410">
  &nbsp;&nbsp;
  <img src="docs/settings-preview.png" alt="REA-Snip settings: pick any AI provider, or none" width="380">
</p>

snip a website, get the CSS. snip a movie still, get the prompt. drop in a beat, get the levels and the spectrogram. it's the same box every time.

## four modes. four different kinds of nosy.

| key | mode | what you walk away with |
| :-: | --- | --- |
| **`1`** | **auto** | "what am i looking at?" it works out what you snipped and pulls the useful part out clean. |
| **`2`** | **deep ui** | the design, taken apart. measured hex colors, contrast scores, type, spacing, where your eye lands first, and a `:root` block you can paste. |
| **`3`** | **vibe** | the look, turned into words. ready-to-paste prompts for Midjourney, Flux, Kling, Veo, Seedance and Runway. the words "cinematic", "masterpiece" and "8k" are banned. on purpose. |
| **`4`** | **raw rea** | everything. the app, the url, the files, the code, the math behind it, what's strong, what's weak, and what to fix. |

wrong mode? click another tab on the result. same snip, new answer. you don't have to go find it again.

press **`C`** before you snip and it grabs a 6-frame burst, so it can measure how something *moves*, not just how it looks.

<p align="center">
  <img src="docs/in-use.jpg" alt="Dramatization: someone at a desk at night pulling a glowing piece of the screen out into the room" width="100%">
  <br><sub>dramatization. your screen stays in one piece.</sub>
</p>

## get it (about 30 seconds of your effort)

you need Windows 10 or 11 and [Python 3.10+](https://www.python.org/downloads/).

```
git clone https://github.com/jbcsolutions/rea-snip
cd rea-snip
.\setup.bat
```

no git? hit the green **Code** button, download the zip, unzip it, double-click `setup.bat`.

there's no mystery `.exe` in here. setup builds the app **on your computer, from the code you can read right here**, using the compiler Windows already ships with. then it sits in your tray and minds its business.

**no API key? still works.** offline mode measures colors, contrast, texture, motion and audio right on your machine. plug in a model when you want the full written breakdown.

<details>
<summary><b>want it in your right-click menu too?</b></summary>
<br>

this adds "Extract with REA-Snip" to every file, and starts it with Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -AddContextMenu -StartWithWindows
```

changed your mind? this removes all of it and keeps your saved snips:

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

if another app already owns `Ctrl+Alt+S`, REA-Snip picks the next free shortcut and tells you which one.
</details>

## it does more than you think it does

- **anything on screen.** apps, sites, games, your DAW, a paused video.
- **any file.** drag in an image, a song, a video, code, a zip, even an `.exe`.
- **any link.** `Ctrl+V` a url onto the window and it reads the page's public CSS, fonts and media. snip inside a browser and it does that part by itself.
- **the page you're logged into.** there's a bookmarklet in settings that copies the live styles from the tab you're on.

audio and video need `ffmpeg`: `winget install Gyan.FFmpeg`. got the [REA CLI](https://github.com/morluto/rea)? raw mode will use it to look inside Electron apps.

## bring your own brain

click **Set** and pick one. nobody's locking you in.

| | |
| --- | --- |
| **cloud** | OpenAI, Claude, Gemini, Grok, OpenRouter |
| **on your own machine** | Ollama, LM Studio |
| **anything else** | any OpenAI-compatible url |
| **nobody** | offline mode. zero bytes leave your computer. |

there's also an optional [TypeSafe](https://typesafe.ai) Jev key for faster sorting. skip it and sorting happens locally.

## where your snips go. for real.

- **there's no REA-Snip server.** no account, no telemetry. i can't see your snips, and i don't want to.
- **use a cloud model, and your snip goes to that company.** just that one, with your key. use Ollama, LM Studio or offline mode and the picture stays home.
- **links get visited.** snip a browser tab and it fetches that public page to read the CSS. offline mode turns that off.
- **there's a privacy shield.** if it spots a password field, a password manager, or something shaped like an API key or card number, it blocks the upload and asks you first.
- **the shield isn't magic.** it reads the text Windows can see, not the pixels. a key inside a *picture* can slip past it. don't snip your secrets.
- **your history is yours.** captures save to `%LOCALAPPDATA%\REA-Snip\captures`.

## look under the hood

that's kind of the whole point.

| file | what it does |
| --- | --- |
| `src/ReaSnip.cs` | the app: tray, hotkey, the box you drag, the result window. no Electron. |
| `engine/forensics.py` | the measuring: color, contrast, texture, motion, audio, secrets |
| `engine/prompts.py` | exactly what the model gets asked, in every mode |
| `engine/providers.py` | every model it can talk to |
| `tests/test_rea_snip.py` | seven checks, no API key needed. run it after setup. |

then break it, fix it, and send a PR. if you make it do something i didn't think of, i want to see it.

## one more thing

use it to **learn how good things work**, then go make your own. taking notes is a skill. taking somebody's brand is just taking.

---

<p align="center">
  built by <a href="https://www.instagram.com/jxonthekeyz/"><b>@jxonthekeyz</b></a>. curiosity maxxer. i make open-source AI tools.<br>
  <b>star it</b> so you can find it later. then send it to somebody who'd know exactly what this is.<br><br>
  <sub><a href="LICENSE">MIT</a>. free to use, change and share.</sub>
</p>
