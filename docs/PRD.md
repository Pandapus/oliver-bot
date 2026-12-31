# Oliver: product requirements

**Status:** Draft 4, 2026-12-31
**Name:** "Oliver" is a working title taken from the repo name.

Requirements marked **[O1]**, **[O2]** and so on depend on something not yet known. The matching item is in [section 12](#12-still-to-confirm).

## 1. Summary

Oliver is a desktop app for Ubuntu that connects a local language model to a Discord account. It starts llama.cpp, loads the model, and replies to direct messages and mentions with a personality the owner writes. The owner does everything in the app and never needs a terminal.

It is a hobby project, made mainly for one Discord server and a small group of friends. Anyone else who messages the account also gets an answer.

## 2. Goals and non-goals

### Goals

1. Go from opening the app to a working chatbot in one click after first-time setup.
2. Reply to DMs and mentions in character, using a private prompt.
3. Give each person their own conversation and forget it after a period of silence.
4. Make model and behaviour settings adjustable, with sensible defaults.
5. Look professional, clean and minimal.

### Not in version 1

- Tools, web search, file access or running commands. Version 1 only chats.
- Images, voice messages, voice channels, or starting conversations unprompted.
- Remote or browser access to the app.
- Downloading models or installing llama.cpp. Both are already on the PC.
- Long-term memory about people.
- Multiple Discord accounts or several personalities running at once.

## 3. Decisions made

| Topic | Decision |
|---|---|
| Discord account | A normal user account used only by Oliver, separate from the owner's everyday account, with the risk accepted (see 3.1) |
| Agent scope | Chat only |
| Interface | Native desktop app on the Ubuntu PC |
| Context reset | After a set period of inactivity, per person |
| Connecting the account | Discord's own login page in a window inside Oliver |
| Who it answers | Anyone, with a block list and limits (see 3.2) |
| Memory | One per person, shared between DMs and servers (see 3.3) |
| Mentions in channels | It sees only what that person says to it, not the surrounding chat |
| Honesty | It says it is an AI when someone sincerely asks |
| Chat language | Norwegian Bokmål or English, matching the person. Never Nynorsk, Danish or Swedish |
| Model | `Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf` (5.3 GB) |
| Where it runs | Only on the Ubuntu PC, set up in December 2026 together with llama.cpp |
| Getting new versions | A private GitHub repository builds the installer on Linux (see 9.2) |
| Graphics memory | 8 GB or less |

### 3.1 Accepted risk: personal account

Discord prohibits automating normal user accounts and may terminate accounts that do it. The owner knows this and accepts it. The consequences for the design are:

- Discord code sits behind one small interface, so moving to an official bot account later means replacing one module.
- If Discord ends the session or locks the account, Oliver stops and tells the owner. It does not try to log in again.
- Discord changes to its private user API can break Oliver without warning.

### 3.2 Open access with an uncensored model

The chosen model is built not to refuse requests, and strangers can message it. Oliver may therefore write offensive or harmful things to people the owner does not know, from the owner's Discord account. The design reduces this but cannot prevent it:

- The starter personality includes a few editable content limits (P8).
- The owner can block people, limit how much each person can send, and narrow access at any time (D4, D14, D15).
- Testing starts with chosen people only. Access opens to anyone once the replies look right.

### 3.3 Shared memory

Oliver remembers what someone said in a DM when that person mentions it in a server, so it can repeat private details in public. Each message is labelled as private or public for the model, and the starter personality asks it to be discreet. This lowers the risk but is not a guarantee. One person's messages are never visible in another person's conversation.

## 4. Users

- **Owner:** runs the Ubuntu PC, writes the personality and changes settings. Comfortable with a desktop app and should not need a terminal.
- **Chatters:** mostly friends, plus anyone else who messages the account, from any Discord client. They install nothing and never see the prompt or settings.

## 5. Main flows

### First-time setup

1. Open Oliver from the Ubuntu app launcher.
2. **Model:** Oliver looks for `llama-server` and `.gguf` files in common locations. The owner confirms what it found or picks files with a file chooser.
3. **Discord:** log in to Oliver's account on Discord's own page, shown inside the app.
4. **Personality:** write a prompt or start from a short example.
5. **Access:** start with chosen people for testing, or open it to anyone.
6. Press **Start**.

### Everyday use

1. Open Oliver and press **Start**, or have it start automatically at login.
2. The status moves from *Loading model* to *Connecting* to *Online*.
3. Close the window. Oliver keeps running in the system tray.
4. Press **Stop** to disconnect Discord and free the model's memory.

### Someone sends a message

1. Oliver checks that the message is a DM or mention from someone who is not blocked or over the limit.
2. It waits briefly in case more messages follow, then treats them as one.
3. It shows the typing indicator while the model writes.
4. It sends the reply and restarts that person's inactivity timer.

## 6. Functional requirements

**Must** items are required for version 1. **Should** items are wanted but can slip.

### 6.1 Model

| ID | Priority | Requirement |
|---|---|---|
| M1 | Must | Start and stop `llama-server` from the app, with no terminal. |
| M2 | Must | Choose the `llama-server` binary and `.gguf` file with a file chooser, and remember them. |
| M3 | Must | Show the state: *Stopped*, *Loading*, *Ready* or *Error*. *Ready* means the server's health check passes. |
| M4 | Must | Turn common failures into plain messages: file missing, not enough memory, model not supported by this llama.cpp version. Keep the full log available. |
| M5 | Must | Restart after a crash, up to 3 times with increasing delays, then stop and notify the owner. |
| M6 | Must | Never leave a stray model process running after Oliver quits or crashes. |
| M7 | Must | Accept connections only from the same PC. |
| M8 | Must | Never send the model's reasoning text to Discord. Reasoning is off by default. |
| M9 | Should | Show reply speed (tokens per second) and memory use. |

### 6.2 Discord

| ID | Priority | Requirement |
|---|---|---|
| D1 | Must | Connect the account through Discord's login page in a window inside Oliver, including two-factor login. Oliver never reads or stores the password. It keeps the resulting session in the Ubuntu keyring, never in a plain file or log. Pasting a session token is a fallback. |
| D2 | Must | Reply to one-to-one DMs. |
| D3 | Must | In servers and group DMs, reply only when the account is mentioned directly or someone replies to one of its messages with the ping on. Ignore `@everyone`, `@here` and role mentions. |
| D4 | Must | Offer three access levels: *Anyone*, *Chosen servers and people*, and *Chosen people only*. A block list applies at every level. People who are not allowed are ignored silently. |
| D5 | Must | Ignore its own messages, bots and system messages. |
| D6 | Must | Send server replies as Discord replies, so it is clear who is being answered. |
| D7 | Must | Split replies longer than 2,000 characters at natural breaks, without breaking code blocks. |
| D8 | Must | Never ping `@everyone`, `@here` or roles, whatever the model writes. |
| D9 | Must | Respect Discord's rate limits and reconnect after network drops. |
| D10 | Must | Ignore messages that arrived while Oliver was offline. |
| D11 | Must | If the owner types in a conversation from this account, pause Oliver there for a set time (default 10 minutes). |
| D12 | Should | Show the typing indicator while a reply is being written. |
| D13 | Should | Combine messages sent in quick succession into one reply (default wait: 3 seconds). |
| D14 | Must | Limit each person to a set number of replies per minute (default 6), so nobody can take over the model. Extra messages are ignored. |
| D15 | Must | Block or unblock a person from the conversation list or the Access page. |
| D16 | Must | Answer DMs that Discord files as message requests when access is set to *Anyone*. **[O3]** |
| D17 | Must | Never accept friend requests, join servers or open links. The owner does those in Discord. |

### 6.3 Conversations and context

| ID | Priority | Requirement |
|---|---|---|
| C1 | Must | Keep one conversation per person. One person's messages never appear in another's context. |
| C2 | Must | Share that conversation between DMs and servers, and label each message for the model as private or public (see 3.3). |
| C3 | Must | Clear a person's conversation after a set period without messages from them anywhere (default 60 minutes, adjustable from 1 minute to 7 days). |
| C4 | Must | When a conversation outgrows the model's context, drop the oldest messages first. Always keep the personality prompt. |
| C5 | Must | Let the owner clear one conversation or all of them. |
| C6 | Must | Keep conversations in memory only, so quitting Oliver clears them. Message text is not written to logs. |
| C7 | Must | Answer in arrival order, with one reply at a time. |
| C8 | Must | Never include what other people write in a channel. The model sees only what this person addressed to Oliver, in DMs or by mention, plus its own replies to them. |

Clearing context affects only what the model remembers. Messages stay visible in Discord.

### 6.4 Personality

| ID | Priority | Requirement |
|---|---|---|
| P1 | Must | Edit a private system prompt that is included in every request and never posted by Oliver itself. |
| P2 | Must | Apply prompt changes from the next reply, without reloading the model. |
| P3 | Must | Block a reply that repeats a long passage of the prompt word for word, and send a short neutral reply instead. |
| P4 | Must | Provide a test chat inside the app that uses the current prompt and settings without touching Discord. |
| P5 | Should | Save several named personalities and switch between them. |
| P6 | Should | Support placeholders for the chatter's name, the current date and the server name. |
| P7 | Must | Reply in Norwegian Bokmål or English, matching the person. Never reply in Nynorsk, Danish or Swedish. If someone writes in one of those, reply in Bokmål. For any other language, reply in English. |
| P8 | Must | Provide an editable starter personality that covers saying it is an AI when sincerely asked, discretion about DMs, and basic content limits: nothing sexual involving minors, no harassment of real people, no help with serious harm. |
| P9 | Should | Check the language of longer replies before sending, and retry once if the language is wrong. |

**Limit on secrecy:** chatters cannot see the prompt, but a persistent person can often get a model to paraphrase it. P3 catches direct copying only. Do not put passwords or private facts in the prompt.

**Limit on language:** Bokmål and Danish look very alike in short messages, so automatic checks will miss some mistakes. The model's Bokmål must be tested early (milestone 1).

### 6.5 Settings

Changes save automatically. Settings that need a model reload are labelled, and the app offers a **Reload model** button.

| Group | Setting | Default | Needs reload |
|---|---|---|---|
| Replies | Temperature | 0.7 | No |
| Replies | Maximum reply length | 400 tokens | No |
| Replies | Top-p, top-k, min-p, presence penalty (advanced) | 0.8, 20, 0, 1.5 | No |
| Conversation | Clear after inactivity | 60 minutes | No |
| Conversation | Wait for follow-up messages | 3 seconds | No |
| Conversation | Pause when the owner types | 10 minutes | No |
| Access | Who may talk to Oliver | Chosen people during testing, then anyone | No |
| Access | Blocked people | None | No |
| Access | Replies per person per minute | 6 | No |
| Model | Model file | Chosen at setup | Yes |
| Model | Context size | 8,192 tokens | Yes |
| Model | GPU layers | Automatic | Yes |
| Model | Reasoning | Off | Yes |
| Model | Extra `llama-server` options (advanced) | Empty | Yes |
| App | Open at login | Off | No |
| App | Start chatting when opened | Off | No |

Temperature and the advanced reply settings follow the model maker's recommendations for use without reasoning. Context size and reply length are starting points, to be tuned on the PC. **[O1]**

## 7. Interface

One window with a narrow sidebar and four pages.

| Page | Contents |
|---|---|
| **Home** | One Start/Stop button, model and Discord status, active conversations (one row per person, showing where they last wrote and when it clears), recent errors |
| **Personality** | Prompt editor beside the test chat |
| **Access** | Access level, chosen people and servers, blocked people, reply limit |
| **Settings** | Model, replies, conversation and app settings, with advanced options collapsed, plus logs |

```text
┌────────────┬──────────────────────────────────────────────┐
│ Oliver     │                                              │
│            │  ● Online                          [ Stop ]  │
│ Home       │  Model ready · Discord connected             │
│ Personality│                                              │
│ Access     │  Active conversations            Clear all   │
│ Settings   │  ──────────────────────────────────────────  │
│            │  Alex     Direct message    clears in 42 min │
│            │  Sam      #general          clears in 8 min  │
└────────────┴──────────────────────────────────────────────┘
```

Design rules:

- Neutral colours with one accent. Colour otherwise only signals status, always alongside text.
- One type family, generous spacing, no decorative graphics or gradients.
- Follow the system's light or dark theme.
- One primary action per page.
- Plain wording. Technical terms such as "top-p" appear only under Advanced, with a one-line explanation.
- Fully usable by keyboard, with readable contrast.
- The tray icon shows status and offers Open, Start/Stop and Quit.

## 8. Quality requirements

| Area | Requirement |
|---|---|
| Privacy | Conversations go only to Discord and the local model. No telemetry. |
| Security | The Discord session is a full-access credential: keyring only, masked in the interface, removed from logs. Message text is treated as text and never executed. |
| Responsiveness | The window stays responsive while the model loads and writes. |
| Reliability | Runs for 7 days without a restart, and recovers from network drops and model crashes. |
| Installation | One `.deb` file that installs by double-clicking and adds an app launcher icon. |
| Compatibility | The installed Ubuntu version. **[O2]** |

## 9. Technical approach

| Part | Recommendation | Reason |
|---|---|---|
| Language | Python 3 | One language for the whole app, and the most suitable Discord library is in Python |
| Interface | PySide6 (Qt) | Native window, tray support, light and dark themes. Its web view is used only for the Discord login window |
| Discord | `discord.py-self` | Works with personal accounts and closely follows the standard `discord.py`, which eases a later move to a bot account |
| Model | `llama-server` run by the app | Provides health checks, chat formatting and streaming over a local HTTP API |
| Settings | A local file, with the Discord session in the keyring | Simple, and keeps the credential separate |

```text
 Discord ◄──► Discord module ──► Conversation manager ──► Model module ──► llama-server
                                        ▲                      ▲          (this PC only)
                                        └────── Interface ─────┘
```

**Discord app:** Oliver connects to Discord directly and does not need the installed Discord app. That app can stay open on the same account to watch conversations or step in.

**Alternative considered:** controlling the Discord app with simulated clicks and typing. It breaks when Discord's layout changes, takes over the desktop, and is still account automation, so it does not remove the risk in 3.1.

**Model fit:** the installed Q4_K_M file is 5.3 GB. It should fit on an 8 GB graphics card with room for conversation. With 6 GB or less it may not fit fully and would run partly on the processor, which is slower. **[O1]**

**llama.cpp versions:** the model needs a build from after March 2026, and the December 2026 install should meet that. Options and defaults change between releases, so Oliver sets the address and port explicitly and checks which options the installed version supports before using them. **[O2]**

### 9.1 Two separate PCs

| | Windows PC | Ubuntu PC |
|---|---|---|
| Purpose | Writing code and running automated tests | Running Oliver |
| Discord | The owner's personal account, which Oliver never uses | Oliver's own account |
| Model and llama.cpp | Not used. Tests use a stand-in | Installed here |

- Oliver's account is never logged in on the Windows PC, and nothing in this project reads the Discord app, browser sessions or saved logins there.
- Automated tests never contact Discord. They use stand-ins for Discord and the model.
- Nothing about the Windows PC (paths, graphics card, installed programs) is assumed to be true of the Ubuntu PC. Oliver detects these when it runs, or the owner picks them.
- The connection test, model, keyring, tray, login window and `.deb` package can only be confirmed on the Ubuntu PC. Until then they count as untested.
- The `.deb` is built on Linux, not on Windows (see 9.2).

### 9.2 Getting new versions to the Ubuntu PC

1. Code is pushed from the Windows PC to a private GitHub repository.
2. GitHub runs the automated tests and builds the `.deb` on Linux. A failed test means no new version.
3. The `.deb` appears on the repository's Releases page with a version number and a short list of changes.
4. On the Ubuntu PC, the owner signs in to GitHub in the browser, downloads the file and double-clicks it to install.

- Installing a new version keeps the settings, personality and Discord login.
- The repository never contains the Discord session, the owner's personality prompt, conversations, logs or the model file.
- Oliver does not update itself in version 1. The owner chooses when to install.
- The connection test is delivered the same way, so the route is proven before the real app depends on it.

## 10. Milestones

1. **Model control:** choose, start, stop and monitor the model, with a working test chat. Check speed, memory use and Bokmål quality on the Ubuntu PC.
2. **Discord:** log in, reply to DMs and mentions, enforce access, blocking and limits.
3. **Conversations:** one memory per person, inactivity clearing, trimming, owner pause.
4. **Finish:** full interface, tray, setup flow, error messages.
5. **Package:** `.deb` file and a 7-day run on the Ubuntu PC.

The riskiest assumption is that the account connects reliably, so a minimal connection test comes before milestone 1. It also checks login through the in-app window and how message requests behave.

## 11. Version 1 is done when

- [ ] A fresh install reaches *Online* without opening a terminal.
- [ ] After setup, one click starts the model and Discord.
- [ ] An allowed friend gets an in-character reply to a DM and to a mention.
- [ ] A blocked person, a bot and an `@everyone` message get no reply. With access set to *Chosen people only*, neither does anyone else.
- [ ] A person who sends too many messages is limited, and others still get answers.
- [ ] Two people chatting at once never see each other's context.
- [ ] A fact shared in a DM is remembered when the same person mentions Oliver in a channel.
- [ ] In a set of 30 test messages, Norwegian ones get Bokmål, English ones get English, and none get Nynorsk, Danish or Swedish.
- [ ] Asked sincerely whether it is an AI, Oliver says yes.
- [ ] With the timeout set to 1 minute, Oliver has forgotten the conversation after a minute of silence.
- [ ] Killing the model process leads to automatic recovery.
- [ ] Quitting Oliver leaves no model process behind.
- [ ] The Discord session does not appear in any settings file or log.

## 12. Still to confirm

The original questions are settled, apart from the PC details in O1 and O2.

| # | To confirm | Assumed for now |
|---|---|---|
| O1 | The exact graphics card and its memory | 8 GB |
| O2 | The Ubuntu version number, and how llama.cpp was installed (this decides where Oliver looks for it) | A current Ubuntu release and a December 2026 llama.cpp build that includes `llama-server` |
| O3 | Whether Oliver can answer message requests from strangers without the owner accepting them first | Yes, to be checked in the connection test. If not, the owner accepts them in Discord. |

## 13. References

- [Discord: Automated user accounts (self-bots)](https://support.discord.com/hc/articles/115002192352)
- [discord.py-self](https://github.com/dolfies/discord.py-self)
- [llama-server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- [Model page: Qwen3.5-9B-Uncensored-HauhauCS-Aggressive](https://huggingface.co/HauhauCS/Qwen3.5-9B-Uncensored-HauhauCS-Aggressive)
- [Base model: Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B)
