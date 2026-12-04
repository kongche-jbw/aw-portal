"use strict";

const preview = document.querySelector(".schematic");
if (preview) {
  const roles = preview.querySelectorAll("[data-role]");
  for (const button of roles) {
    button.addEventListener("click", () => {
      const selected = button.dataset.role;
      preview.classList.add("interacting");
      roles.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      preview.querySelectorAll("[data-role-note]").forEach(note => {
        note.hidden = note.dataset.roleNote !== selected;
      });
      preview.querySelectorAll("[data-layer]").forEach(layer => {
        layer.classList.toggle("selected", layer.dataset.layer === selected);
      });
    });
  }
}

const modules = [...document.querySelectorAll(".module")];
const filters = [...document.querySelectorAll("[data-filter]")];
function filterModules(group) {
  for (const module of modules) {
    module.hidden = group !== "all" && module.dataset.group !== group;
  }
  for (const button of filters) {
    button.setAttribute("aria-pressed", String(button.dataset.filter === group));
  }
  const count = modules.filter(module => !module.hidden).length;
  document.querySelector(".result-count").textContent = "共 " + count + " 个模块";
}
filters.forEach(button => {
  button.addEventListener("click", () => filterModules(button.dataset.filter));
});

function revealFragment() {
  const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (!target) return;
  const details = target.closest("details");
  if (details) {
    if (details.hidden && details.classList.contains("module")) filterModules("all");
    details.open = true;
    target.scrollIntoView({block: "start"});
  }
}
window.addEventListener("hashchange", revealFragment);
document.addEventListener("click", event => {
  const anchor = event.target.closest('a[href^="#"]');
  if (anchor && anchor.hash === location.hash) revealFragment();
});
revealFragment();

const sections = [...document.querySelectorAll(".prose h2[id], .prose h3[id]")];
const tocLinks = [...document.querySelectorAll(".toc a")];
if (sections.length && "IntersectionObserver" in window) {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      tocLinks.forEach(link => {
        link.classList.toggle("active", decodeURIComponent(link.hash.slice(1)) === entry.target.id);
      });
    }
  }, {rootMargin: "-15% 0px -65%"});
  sections.forEach(section => observer.observe(section));
}

const capability = document.querySelector(".bp-matrix");
if (capability) {
  const toggle = document.getElementById("show-optin");
  if (toggle) {
    const apply = () => capability.classList.toggle("hide-optin", !toggle.checked);
    toggle.addEventListener("change", apply);
    apply();
  }
  let hot = [];
  const clear = () => { hot.forEach(node => node.classList.remove("hot")); hot = []; };
  capability.addEventListener("mouseover", event => {
    const cell = event.target.closest("[data-col]");
    clear();
    if (!cell) return;
    hot = [...capability.querySelectorAll('[data-col="' + cell.dataset.col + '"]')];
    hot.forEach(node => node.classList.add("hot"));
  });
  capability.addEventListener("mouseleave", clear);
}
