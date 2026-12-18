const video = document.querySelector("video");
const play = document.querySelector("#play");
const chapters = [...document.querySelectorAll("[data-t]")];
const languages = document.querySelectorAll(".languages button");
const url = new URL(location.href);

function setLanguage(lang) {
  document.documentElement.lang = lang;
  for (const item of document.querySelectorAll("[data-fr]")) {
    item.dataset.en ??= item.textContent;
    item.textContent = item.dataset[lang];
  }
  for (const link of document.querySelectorAll("[data-file]")) {
    link.href = "/" + link.dataset.file + "-" + lang + ".pdf";
  }
  for (const button of languages) button.setAttribute("aria-pressed", button.lang === lang);
  for (const track of video.textTracks) {
    track.mode = track.language === lang && lang === "fr" ? "showing" : "disabled";
  }
  document.title = "Rive · " + document.querySelector("h1").textContent;
}

for (const button of languages) button.onclick = () => {
  setLanguage(button.lang);
  url.searchParams.set("lang", button.lang);
  history.replaceState(null, "", url);
};
setLanguage(url.searchParams.get("lang") === "fr" ? "fr" : "en");

function highlight() {
  const current = chapters.filter(button => Number(button.dataset.t) <= video.currentTime + 0.02).at(-1);
  for (const button of chapters) {
    if (button === current) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
}

// Some static hosts ignore Range and return the entire MP4. In that case
// reuse the same response as a local seekable source for the chapter links.
async function loadMovie() {
  const src = video.dataset.src;
  try {
    const response = await fetch(src, { headers: { Range: "bytes=0-0" } });
    if (response.status === 200) {
      video.src = URL.createObjectURL(await response.blob());
      return;
    }
  } catch {
    // A network interruption can still recover via the native player.
  }
  video.src = src;
}

let seek = Number(url.searchParams.get("t"));
let requested = false;
video.addEventListener("loadedmetadata", () => {
  if (seek > 0 && seek < video.duration) {
    video.currentTime = seek;
    highlight();
  }
}, {once: true});
const ready = loadMovie();
async function start() {
  if (requested) return;
  requested = true;
  play.setAttribute("aria-busy", "true");
  try {
    await ready;
    await video.play();
  } catch {
    // Native controls and the download remain available if playback is blocked.
    play.hidden = true;
  } finally {
    requested = false;
    play.removeAttribute("aria-busy");
  }
}
play.hidden = false;
play.onclick = start;
video.addEventListener("play", () => { play.hidden = true; });
video.addEventListener("ended", () => { play.hidden = false; });
video.addEventListener("timeupdate", highlight);
for (const button of chapters) button.onclick = () => {
  seek = Number(button.dataset.t);
  if (video.readyState) video.currentTime = seek;
  url.searchParams.set("t", button.dataset.t);
  history.replaceState(null, "", url);
  if (video.getBoundingClientRect().top < 0) video.scrollIntoView({block: "center"});
  start();
};
