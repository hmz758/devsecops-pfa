const $ = (id) => document.getElementById(id);
const say = (text) => { $("message").textContent = text; };

async function api(method, path, data) {
  const options = { method };
  if (data) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const payload = response.status === 204 ? null : await response.json();
  if (!response.ok) throw new Error(payload.error);
  return payload;
}

const run = (task) => task().catch((error) => say(error.message));

async function refresh() {
  const rows = await api("GET", "/api/courses?q=" + encodeURIComponent($("search").value));
  $("courses").replaceChildren(...rows.map((course) => {
    const item = document.createElement("li");
    const title = document.createElement("strong");
    const info = document.createElement("small");
    const text = document.createElement("p");
    const button = document.createElement("button");
    // textContent (et non innerHTML) : le contenu saisi ne peut pas injecter de script.
    title.textContent = course.title;
    info.textContent = `par ${course.author}, ${course.enrolled} inscrit(s)`;
    text.textContent = course.description;
    button.textContent = "S'inscrire";
    button.className = "secondary";
    button.addEventListener("click", () => run(async () => {
      await api("POST", `/api/courses/${course.id}/enrol`);
      say("Inscription enregistrée");
      await refresh();
    }));
    item.append(title, info, text, button);
    return item;
  }));
}

function signedIn(name) {
  $("auth").hidden = Boolean(name);
  $("new-course").hidden = !name;
  say(name ? `Connecté : ${name}` : "Déconnecté");
}

$("auth-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  run(async () => {
    signedIn((await api("POST", "/api/" + event.submitter.dataset.action, data)).username);
    event.target.reset();
  });
});
$("course-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  run(async () => { await api("POST", "/api/courses", data); event.target.reset(); say("Cours publié"); await refresh(); });
});
$("logout").addEventListener("click", () => run(async () => { await api("POST", "/api/logout"); signedIn(null); }));
$("search").addEventListener("input", () => run(refresh));
run(refresh);
