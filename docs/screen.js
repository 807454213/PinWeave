"use strict";
const movie = document.querySelector("#movie");
const chapters = Array.from(document.querySelectorAll(".chapters a"));
const positions = chapters.map(link => Number(link.hash.slice(3)));
const feedback = document.querySelector("#status");
const source = new URL(movie.querySelector("source").src);
let loading;
let request = 0;

function message(text) {
  feedback.textContent = text;
  feedback.hidden = !text;
}

function metadata() {
  if (movie.error) return Promise.reject(movie.error);
  if (movie.readyState >= 1) return Promise.resolve();
  return new Promise((resolve,reject) => {
    const done = () => {
      movie.removeEventListener("loadedmetadata", done);
      movie.removeEventListener("error", done);
      if (movie.error) reject(movie.error);
      else resolve();
    };
    movie.addEventListener("loadedmetadata", done);
    movie.addEventListener("error", done);
  });
}

// Some static servers ignore Range. Keep normal playback streaming and only
// buffer the complete local file when the viewer requests an unavailable time.
async function loadWholeMovie() {
  const response = await fetch(source, {mode:"same-origin"});
  if (!response.ok) throw new Error("Video unavailable");
  const file = await response.blob();
  movie.src = URL.createObjectURL(file);
  await metadata();
}

async function jump(seconds) {
  const ticket = ++request;
  movie.preload = "auto";
  message("正在定位章节…");
  try {
    await metadata();
    if (ticket !== request) return;
    const ranges = movie.seekable;
    const end = ranges.length ? ranges.end(ranges.length - 1) : 0;
    if (loading || (seconds > end && /^https?:$/.test(source.protocol))) {
      message("正在载入完整视频以跳转章节，约 9.3 MB…");
      loading ??= loadWholeMovie();
      await loading;
    }
    if (ticket !== request) return;
    movie.currentTime = seconds;
    showChapter();
  } catch {
    loading = undefined;
    if (ticket === request) message("章节未能载入。请使用播放器，或点“下载视频”离线观看。");
    return;
  }
  message("");
  try {
    await movie.play();
  } catch {
    if (ticket === request && movie.paused) {
      message("已定位章节。点播放器中的播放键继续。");
      movie.focus({preventScroll:true});
    }
  }
}
function showChapter() {
  let active = 0;
  for (let n = 1; n < positions.length; n++) {
    if (movie.currentTime >= positions[n] - 0.01) active = n;
  }
  chapters.forEach((link,n) => {
    if (active === n) link.setAttribute("aria-current","true");
    else link.removeAttribute("aria-current");
  });
}
chapters.forEach((link,n) => link.addEventListener("click", event => {
  if (movie.error || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (window.matchMedia("(max-width: 900px)").matches) movie.scrollIntoView({block:"center"});
  jump(positions[n]);
}));
movie.addEventListener("playing", () => message(""));
movie.addEventListener("error", () => message("播放失败。可点“下载视频”用本地播放器观看。"));
movie.addEventListener("timeupdate", showChapter);
movie.addEventListener("seeked", showChapter);
