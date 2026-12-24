# Scentless Apprentice

Private design package for one Blackstomp pedal in a Hammond 1590BB. ESP32-A1S, ES8388, hand-soldered through-hole board, drop-in printed chassis.

The work order is [AGENT_PROMPT.md](AGENT_PROMPT.md). A new session loads this repo and reads that file.

```
Repo: https://github.com/theesfeld/scentless-apprentice
Read AGENT_PROMPT.md and finish that package.
Where a file and the prompt disagree, the file wins, except the activated-LED section, which is not on the board yet.
Do not push, and do not make the repo public.
```

This package is not finished. The board on `FAB/PCB/` still has open routes. The bright full-color activated LED is specified in the work order and is not in the board yet. There are no Gerbers and no Cycles stills yet.

The chassis and clamp STLs are Blender boolean unions, in millimetres. Do not replace them with the mesh the mechanical script concatenates.
