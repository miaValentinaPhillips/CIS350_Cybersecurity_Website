const modulesPanel = document.getElementById('training-modules');
const modulesUrl = modulesPanel.dataset.url;
const modulesStatus = document.getElementById('modules-status');
const retryModules = document.getElementById('retry-modules');

let requestPending = false;


/**
 * Starts or resumes a training attempt and opens its training page.
 *
 * @param {number} moduleId The selected training module identifier.
 * @return {!Promise<void>}
 */
async function startTraining(moduleId) {
  if (requestPending) {
    return;
  }

  requestPending = true;

  const buttons = modulesPanel.querySelectorAll('button');

  for (const button of buttons) {
    button.disabled = true;
  }

  modulesStatus.textContent = 'Opening training…';

  try {
    const attempt = await trainingRequest(
        modulesUrl + '/' + moduleId + '/start', {});

    window.location.assign(
        modulesUrl + '/attempt/' + attempt.attempt_id);
  } catch (error) {
    modulesStatus.textContent = error.message;

    for (const button of buttons) {
      button.disabled = false;
    }

    requestPending = false;
  }
}


/**
 * Loads available training modules and creates their selection controls.
 *
 * @return {!Promise<void>}
 */
async function loadModules() {
  if (requestPending) {
    return;
  }

  requestPending = true;

  retryModules.hidden = true;
  modulesStatus.textContent = 'Loading available modules…';

  modulesPanel.replaceChildren();

  try {
    const modules = await trainingRequest(modulesUrl);

    for (const module of modules) {
      const card = document.createElement('article');
      card.className = 'training-card';

      const heading = document.createElement('h3');
      heading.textContent = module.module_name;

      const description = document.createElement('p');
      description.textContent = module.description;

      const start = document.createElement('button');
      start.type = 'button';
      start.className = 'button button-dark';
      start.textContent = 'Start or resume training';

      start.setAttribute(
          'aria-label',
          'Start or resume training: ' + module.module_name);

      start.addEventListener('click', () => {
        startTraining(module.module_id);
      });

      card.append(heading, description, start);
      modulesPanel.append(card);
    }

    modulesStatus.textContent = modules.length
      ? ''
      : 'No training modules are available yet.';
  } catch (error) {
    modulesStatus.textContent = error.message;

    retryModules.hidden = false;
    retryModules.focus();
  } finally {
    requestPending = false;
  }
}


// Register dashboard event handlers.
retryModules.addEventListener('click', loadModules);

document.addEventListener('DOMContentLoaded', loadModules, {
  once: true,
});
