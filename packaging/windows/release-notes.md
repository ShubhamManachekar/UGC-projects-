**UGC studio for Windows.** Make a short video from idea to finished file, on your own PC. Everything it needs is inside: no Python, no Command Prompt.

1. Download `@SETUP@` and open it.
2. Pick the folder for your videos. If you already use UGC studio from a folder such as `E:\ugc`, the installer finds it and offers it. Nothing there is moved or removed.
3. Open **UGC studio** from the Start menu.

**Update:** close UGC studio, then open the new installer. Your videos, pictures and keys stay as they are.

**Two parts are separate, and only for 3D sets and the mascot:**

- **Blender** draws the 3D sets. It's a free program of its own: install it from [blender.org](https://www.blender.org/download/), then open Tools in the app, which finds it by itself.
- **The mascot's pack** is a zip with its ready-made pictures. Add it under Tools with **Add the pack**.

Everything else works without them.

It needs 64-bit Windows 10 (1809 or newer) or Windows 11.

**Windows may say "Windows protected your PC"**, because the installer isn't signed with a paid certificate. Check that the file's SHA-256 is the one below before you go on. Leave Windows' protection switched on.

```
@SHA@  @SETUP@
```

Gemini, ChatGPT and Claude accounts are connected in the app under Tools, through each company's own tool. The app never posts anything and has no keys inside.

`@SOURCE@` is the source code of the ffmpeg inside, under the GPL. Every other part and its licence is listed in the app's `licenses` folder.
