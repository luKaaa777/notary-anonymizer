# Anonimizator

A local app for Romanian notaries. It hides client names, addresses, CNPs and ID
card series and numbers in .docx and .pdf files. The page runs in the browser at
`http://127.0.0.1:8765/`, and the files never leave the PC except in Online mode.
The interface is in Romanian, and all of its text is in `app/static/ro.json`.

## Start

- Windows: double-click `start.bat`. Linux or macOS: `./start.sh`.
- Requires Python 3.12 or newer. The first start installs the dependencies into `.venv`.
- Local mode needs [Ollama](https://ollama.com) running, with the model pulled
  (`ollama pull qwen3:8b`). The model name can be changed in **Setări**.
- Online mode uses the Claude API. The API key is entered in **Setări**.

Settings are stored in `~/.anonimizator/config.json`, readable only by the user.
`config.example.json` shows the fields.

## How it works

- `app/detect/rules.py` finds CNPs (date and checksum checked) and the series and
  number of an ID card. A number counts only when it is tied to a series or to the
  name of an ID document, so land-book and cadastral numbers are left alone.
- `app/detect/wording.py` finds names and addresses from the fixed wording of deeds
  ("Subsemnatul …, domiciliat în …"). Its hits are joined with the model's.
- `app/detect/llm.py` sends the text in chunks to the model, with every ID already
  replaced by tokens such as `[CNP_1]`. Any returned string that is not in the chunk
  is discarded.
- `app/detect/merge.py` finds every occurrence of a hidden string regardless of case,
  spacing, ș/ş and ț/ţ, or a hyphen at a line end. The same code decides what to cut
  and checks the finished file.
- `app/handlers/` deletes the text from every XML part of a .docx, or applies real
  redactions to a .pdf. Each output is read again before it is handed over, and a
  file that still contains a hidden string is refused.

## Windows app

`Anonimizator-Setup-<version>.exe` is all a notary needs. It installs for the current
Windows user (no administrator rights) and carries:

- the app, built with PyInstaller (`packaging/anonimizator.spec`), opening in a window
  of its own (Microsoft Edge in app mode, present on every Windows 10 and 11);
- Tesseract with Romanian, for scanned PDFs;
- llama.cpp's `llama-server`, the local model engine (no Ollama needed).

The model, Qwen3-8B Q4_K_M (5 GB), is downloaded once on first start, checked against
its pinned SHA-256 and kept in `%LOCALAPPDATA%\Anonimizator\modele`. Until it is ready,
names and addresses come from the rules, and the page says so.

### Releases and updates

```
git tag v1.2.3
git push origin v1.2.3
```

GitHub Actions (`.github/workflows/release.yml`) then, on Windows: fetches the parts
(each checked by SHA-256), runs all tests, builds the program and the installer,
installs it silently and anonymizes two invented deeds with the installed app and the
real model, and only then signs and publishes the release. "Run workflow" on the
Actions page does the same without publishing.

Every installed app reads `latest.json` of the newest release two minutes after it
starts and then every hour. The file is signed with an Ed25519 key; the apps hold only
the public key (`app/updater.py`) and ignore anything not signed with it. A newer
installer is downloaded, compared with the SHA-256 in the signed file, and run silently
once no document is being processed; the app then reopens by itself.

The private key is the GitHub secret `UPDATE_SIGNING_KEY`, with a copy at
`~/.config/anonimizator-release/update_signing_key.pem` on the developer's PC. Keep a
backup of it: without it no update can reach the installed apps, and they would need
to be reinstalled by hand with a new key.

### Inspecting a refused PDF

The final check refuses a PDF in which a hidden string can still be read. To look at
such a file, set `"skip_final_check": true` in `~/.anonimizator/config.json` on that PC
only, and remove it afterwards. `python -m tests.diagnose_pdf file.pdf` explains a
refusal without printing the document's text.

## Tests

    pip install -r requirements-dev.txt
    python -m pytest
    python -m tests.make_fixtures       # regenerates the fake deeds in tests/fixtures
    python -m tests.eval_model qwen3:8b   # scores a local model on those deeds (`none` = rules only)

All people, addresses and IDs in `tests/` are invented. Never test with real client files.

## Licence note

PyMuPDF is AGPL. That is fine for a free, open-source tool. Selling the app or keeping
its code closed requires a commercial licence from Artifex. It is pinned below 2.0
because 2.x pulls in an AI runtime and layout packages that this app does not use.
