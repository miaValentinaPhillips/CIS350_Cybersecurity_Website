const modulesPanel = document.getElementById("training-modules");
const modulesUrl = modulesPanel.dataset.url;
const modulesStatus = document.getElementById("modules-status");
const retryModules = document.getElementById("retry-modules");

/**
 * Starts one attempt and opens the training page for the returned attempt ID.
 * @param {number} moduleId Selected module.
 * @return {Promise<void>}
 */
async function startTraining(moduleId) {
  const buttons = modulesPanel.querySelectorAll("button");
  for (const button of buttons) button.disabled = true;
  modulesStatus.textContent = "Starting training…";
  try {
    const attempt = await trainingRequest(modulesUrl + "/" + moduleId + "/start", {});
    window.location.assign(modulesUrl + "/attempt/" + attempt.attempt_id);
  } catch (error) {
    modulesStatus.textContent = error.message;
    for (const button of buttons) button.disabled = false;
  }
}

/** Loads available modules and attaches a start button to each one.
 * @return {Promise<void>}
 */
async function loadModules() {
  retryModules.hidden = true;
  modulesStatus.textContent = "Loading available modules…";
  try {
    const modules = await trainingRequest(modulesUrl);
    modulesPanel.replaceChildren();
    for (const module of modules) {
      const card = document.createElement("article");
      card.className = "training-card";
      const heading = document.createElement("h3");
      heading.textContent = module.module_name;
      const description = document.createElement("p");
      description.textContent = module.description;
      const start = document.createElement("button");
      start.type = "button";
      start.className = "button button-dark";
      start.textContent = "Start training";
      start.setAttribute("aria-label", "Start training: " + module.module_name);
      start.addEventListener("click", () => startTraining(module.module_id));
      card.append(heading, description, start);
      modulesPanel.append(card);
    }
    modulesStatus.textContent = modules.length ? "" : "No training modules are available yet.";
  } catch (error) {
    modulesStatus.textContent = error.message;
    retryModules.hidden = false;
    retryModules.focus();
  }
}

retryModules.addEventListener("click", loadModules);
document.addEventListener("DOMContentLoaded", loadModules, { once: true });
