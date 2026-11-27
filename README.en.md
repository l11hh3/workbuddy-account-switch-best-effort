# WorkBuddy Account Switcher

![License](https://img.shields.io/badge/license-MIT-blue)
![Platform](https://img.shields.io/badge/platform-Windows-0078d4)
![Python](https://img.shields.io/badge/python-3.9%2B-3776ab)
![Deps](https://img.shields.io/badge/dependencies-none-brightgreen)

[简体中文](README.md) | English

> Switch between WorkBuddy desktop accounts with one click — no logout, no SMS code every time.
> No process injection, no patching the installer, no debug port. It just swaps one local session file.

![Panel](docs/panel.png)

---

## The problem

The WorkBuddy desktop client only holds one signed-in account. Switching means: sign out → sign in → wait for the SMS code → type it in. Twice a day is annoying. Ten times a day is unbearable.

This tool takes a blunt approach: **keep a full copy of each account's login state, and put the right copy back when switching.** You log in once per account (unavoidable), then it's one click.

## How it works

WorkBuddy stores its session in a single local file:

```
%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info
```

It contains an encrypted token (AES-GCM envelope tied to the machine key) — not plaintext, and not forgeable. But the file as a whole can be copied: keep one copy per account, and on switch overwrite the live file with the target copy, then restart the client.

The tool only does three things:

1. Save / restore that session file (`switch.py save` / `use`)
2. Optionally re-assign local conversations to the active account, so both accounts share one "Recent" list
3. Close the client → swap the file → start it again

**What it does not do**: it never reads the token in plaintext, never sends anything over the network, never injects code into the client process, never modifies the installer, and never enables `--remote-debugging-port`.

## Install

Requirements: Windows 10/11, WorkBuddy desktop client installed, Python 3.9+ on PATH.

```bat
git clone https://github.com/l11hh3/workbuddy-account-switch-best-effort.git
cd workbuddy-account-switch-best-effort
```

No git? Grab the zip from the [latest Release](https://github.com/l11hh3/workbuddy-account-switch-best-effort/releases/latest) and unpack it.

## First run (once per account)

1. Start WorkBuddy, sign in to the **first** account, then run:

```bat
python switch.py save --name Personal
```

2. Sign out in the client, sign in to the **second** account, then run:

```bat
python switch.py save --name Work
```

3. Open the panel:

```bat
pythonw panel.py
```

Or just double-click `install.cmd` — it saves the current account, enables auto-start and opens the panel.

From now on, the panel's buttons switch between accounts **without any SMS code**.

## Daily use

### Panel (recommended)

A small window showing the active account with one button per other account.

- Auto-start: `python switch.py startup on` (drops a `WorkBuddyPanel.vbs` into the Startup folder — launches on login with no console flash; turn off with `off`)
- Close the window any time; nothing else is affected

### Command line

```bat
python switch.py list                  :: list saved accounts
python switch.py use Work              :: switch to "Work" (a uid prefix works too)
python switch.py toggle                :: switch to the other account (fastest with two)
python switch.py use Work --dry        :: dry run, prints what would happen
python switch.py use Work --no-sync    :: switch without merging the Recent list
python switch.py status --json         :: machine-readable state
python switch.py rename <uid> Backup   :: rename an account
python switch.py clean                 :: clean database backups (keeps the newest)
```

The client is closed and reopened during a switch. **Your current conversation is not lost** — sessions live in the local database.

## Sharing the "Recent" list (optional)

Enabled by default. On switch, local conversations are re-assigned to the target account, so both accounts see the same task list.

- Disable: `python switch.py use Work --no-sync`
- Only rows with `transport='local'` are touched; cloud-synced sessions are left alone
- The database is backed up before every switch, and old backups are pruned after success, so disk usage stays flat

## Sharing long-term memory (optional)

WorkBuddy keeps `MEMORY.md` / `USER.md` per account, so after switching you read the other account's copy.
On every switch the tool copies the **newer** file to the other account directory on the same machine.

- Local files only (`%USERPROFILE%\.workbuddy\user-*-personal\`); nothing is uploaded, cloud memory is untouched
- The file being overwritten is backed up to `account-switch\memory-backup\` (last 6 kept)
- Opt out: `python switch.py use Work --no-memory`
- Run it alone: `python switch.py syncmem`

## Safety and risks

**What it does for you**

- After swapping, it re-reads the account uid and **rolls back automatically** on mismatch
- Database is backed up before each switch and pruned after success (one snapshot kept)
- Fully offline: no telemetry, no uploads, no external calls

**What you should know**

- This is not an official feature. Multi-account switching is an unofficial use of the client — **you own the account risk**.
- Typical risk-control triggers are: many devices / unusual locations, very frequent requests, account sharing. Two of your own accounts on one machine, switched occasionally, is low risk — but don't switch dozens of times a day or run batch jobs on both accounts at once.
- A major client update may change the session format. If that happens, `save` / `use` will complain that it can't read the uid; sign in once more and `save` again.
- Session snapshots expire (access token ~28 days, refresh token ~30 days). An account you haven't used for a month will ask you to sign in again — just re-save it.

**How it differs from injection-based tools**

Some tools attach over `--remote-debugging-port` and inject a panel into the client. That enables more features (seamless login, themes, session migration), but it adds a debug port and foreign scripts to the client process — an easier signature to detect. This project chooses the boring, quiet path: it only touches a file on disk. The client has no idea anything happened. The price is a client restart (a few seconds) and no fancy extras.

## Uninstall

```bat
python switch.py startup off
```

Then delete:

```
%USERPROFILE%\.workbuddy\account-switch\
this folder
```

Nothing else is left behind.

## FAQ

**It asks me to sign in again after switching.**
The snapshot expired. Sign in once and run `python switch.py save` to overwrite it.

**"WorkBuddy.exe not found".**
Set the `WORKBUDDY_EXE` environment variable to the client executable, e.g.
`set WORKBUDDY_EXE=D:\Apps\WorkBuddy\WorkBuddy.exe`

**macOS / Linux?**
Only Windows paths are implemented. The macOS equivalent would be
`~/Library/Application Support/CodeBuddyExtension/...`, but it is untested. PRs welcome.

**Will it mix up my two accounts' data?**
Conversations are filtered by account. The tool either keeps them separate (`--no-sync`) or merges the list (default). Either way there is only one copy of each conversation — nothing is duplicated or overwritten.

## License

MIT. Use at your own risk; the author is not liable for any loss caused by using this tool.
