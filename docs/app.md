# The app

`ugc app` opens the project in your browser. It is for one person on their own computer, and for
someone who doesn't edit video.

![The script step, with a Hindi script](app/script.png)

## The six steps

| Step | What you do | What runs |
| --- | --- | --- |
| Idea | Say what it's about, pick the look and where it's going. | nothing |
| Script | Write it, paste it, or have it written. | `direction` checks it as you type; `studio` or the crew on your sign-ins writes it |
| Shots | See the plan for each shot: what people see, the camera move, the change to the next shot. Change any of them. | the rules in `direction` and, when it's there, `director` |
| Pictures | Make them, or add your own. | `visuals`, `motion`, `director` |
| Preview | Make the video and watch it, with every quality rule in plain words. | `editor` or `director`, then `quality` |
| Finish | Open the folder and copy the caption, hashtags and first comment. | nothing is posted for you |

![A finished video in the preview step](app/preview.png)

"Animated story" (no filming) needs the `ugc.director` package. Without it, the app offers the two
looks that go over your own clip. For those, a draft can be made with a stand-in before you film.

With Blender installed, a shot can be a 3D room with the channel's mascot in it. Pick the set, the
feeling, the light and the camera move in the Shots step, look at a quick picture, then render:
[3d-sets.md](3d-sets.md).

## What it costs

Each button says **Free**, **On your plan** (a sign-in with its own usage limit, no bill) or a price
in rupees. The server refuses a paid step unless the request repeats the price that was shown, so
a stale page can't spend. Prices are estimates from `config/providers.yaml` and `app/costs.py`.
For Claude, the real cost is counted from the tokens used and shown with the video.

## Where things are kept

`content/` is in the project folder. In the Windows app it is in the folder you picked for your videos.
Each video is a folder in `content/videos/<id>/`: `script.json` in the format every other command
reads, your files in `uploads/`, pictures in `broll/`, and one folder per version in `takes/`.
Making a video again never overwrites an earlier one. Deleting a video moves it to
`content/videos/_bin/`.

## Safety

- It listens on `127.0.0.1` only. Other devices can't reach it, on your Wi-Fi or anywhere else.
- Every request needs a cookie that is made anew at each start. Requests that name another host, or
  that come from another website, are refused.
- The page loads nothing from the internet: fonts, icons and code come with the project.
- **Connect** starts the tool's own sign-in (`agy login`, `codex login`, `claude auth login`) and asks
  the tool whether it worked. The app never opens the tool's credentials and doesn't log what it says.
- Key values are never sent to the page. They are removed from logs and error messages.
- Prompts go through the same content policy as every other command.

## Code

| File | What it does |
| --- | --- |
| `app/server.py` | The local web server: who may ask, files, uploads. |
| `app/api.py` | What the screens and the plain commands can ask for. |
| `app/videos.py` | A video's folder, its script, pictures and takes. |
| `app/jobs.py`, `app/worker.py` | One step at a time in a child process, so it can be stopped. |
| `app/plan.py`, `app/director.py` | Reads the shot plan for the screens, with and without `ugc.director`. |
| `app/stage.py` | The 3D set and mascot choices in the Shots step, their quick looks and previews. |
| `app/costs.py`, `app/plain.py`, `app/services.py` | Prices, plain words for errors and rules, what's signed in and installed. |
| `app/desktop.py` | The app without a terminal, for the [Windows app](windows-app.md). |
| `app/cli.py` | `ugc app`, `new`, `next`, `videos`, `status`, and the headings in `ugc --help`. |
| `app/static/` | The pages. Plain JavaScript modules, no build step. |

The Hindi letters use Anek Devanagari (SIL Open Font License, `app/static/fonts/OFL.txt`), for the
pages and for the words in the video.
