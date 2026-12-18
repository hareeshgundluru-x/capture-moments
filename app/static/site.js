const menu = document.querySelector(".menu");
menu.onclick = () =>
  menu.setAttribute(
    "aria-expanded",
    document.querySelector("#links").classList.toggle("open"),
  );
const day = document.querySelector("#day");
if (day) {
  const time = document.querySelector("#time");
  const slots = [...time.options];
  day.onchange = () =>
    time.replaceChildren(...slots.filter((o) => o.dataset.day === day.value));
  day.onchange();
}
document
  .querySelector("#back")
  ?.addEventListener("click", () => history.back());
document.querySelector("#lookup")?.addEventListener("input", (e) => {
  for (const row of document.querySelectorAll(".person"))
    row.hidden = !row.textContent
      .toLowerCase()
      .includes(e.target.value.toLowerCase());
});
for (const image of document.images) {
  image.onerror = () => {
    image.onerror = null;
    if (image.parentElement.matches(".gallery a")) image.parentElement.href="/static/hero.jpg";
    image.src = "/static/hero.jpg";
  };
  if (image.complete && !image.naturalWidth) image.onerror();
}
document.addEventListener("submit", (e) =>
  e.target.setAttribute("aria-busy", "true"),
);
window.addEventListener("pageshow", () =>
  document
    .querySelectorAll("[aria-busy]")
    .forEach((f) => f.removeAttribute("aria-busy")),
);

const calendar = document.querySelector("#calendar");
if (calendar) {
  const format = new Intl.DateTimeFormat("en-CA", {
    timeZone: calendar.dataset.zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  const parts = Object.fromEntries(
    format.formatToParts(new Date()).map((p) => [p.type, p.value]),
  );
  const today = new Date(+parts.year, +parts.month - 1, +parts.day);
  const month = new Date(today.getFullYear(), today.getMonth(), 1);
  function draw() {
    calendar.innerHTML =
      '<div class="row"><button aria-label="Previous month">←</button><b></b><button aria-label="Next month">→</button></div><div class="days"></div><p>Green · Open &nbsp; Amber · Reserved or past &nbsp; Grey · Blocked</p>';
    calendar.querySelector("b").textContent = month.toLocaleDateString("en", {
      month: "long",
      year: "numeric",
    });
    calendar.querySelectorAll("button").forEach(
      (btn, i) =>
        (btn.onclick = () => {
          month.setMonth(month.getMonth() + (i ? 1 : -1));
          draw();
        }),
    );
    const grid = calendar.querySelector(".days");
    for (const label of ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]) {
      const el = document.createElement("b");
      el.textContent = label;
      grid.append(el);
    }
    for (let i = 0; i < month.getDay(); i++)
      grid.append(document.createElement("span"));
    for (
      let day = new Date(month);
      day.getMonth() === month.getMonth();
      day.setDate(day.getDate() + 1)
    ) {
      const btn = document.createElement("button");
      const key = [
        day.getFullYear(),
        String(day.getMonth() + 1).padStart(2, "0"),
        String(day.getDate()).padStart(2, "0"),
      ].join("-");
      btn.textContent = day.getDate();
      btn.disabled = day < today;
      btn.className = calendar.dataset.blocked.includes(key)
        ? "blocked"
        : calendar.dataset.open.includes(key)
          ? "free"
          : calendar.dataset.days.includes(key)
            ? "taken"
            : "";
      btn.setAttribute("aria-label", key + " " + btn.className);
      btn.onclick = () => {
        document
          .querySelectorAll("[name=day]")
          .forEach((input) => (input.value = key));
        grid
          .querySelectorAll("button")
          .forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      };
      grid.append(btn);
    }
  }
  draw();
}
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    menu.click();
    menu.focus();
  }
});
