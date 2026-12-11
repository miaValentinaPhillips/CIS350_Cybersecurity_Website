/**
 * Toggles the visibility of phishing warning signs in the example email.
 */
function toggleWarningSigns() {
  const revealButton = document.querySelector('#reveal-button');
  const warningSigns = document.querySelector('#warning-signs');
  const emailExample = document.querySelector('#email-example');

  const isExpanded =
      revealButton.getAttribute('aria-expanded') === 'true';
  const shouldShow = !isExpanded;

  warningSigns.hidden = !shouldShow;
  revealButton.setAttribute('aria-expanded', String(shouldShow));
  emailExample.classList.toggle('clues-visible', shouldShow);

  revealButton.textContent = shouldShow
    ? 'Hide warning signs −'
    : 'Reveal warning signs +';
}

const revealButton = document.querySelector('#reveal-button');

if (revealButton) {
  revealButton.addEventListener('click', toggleWarningSigns);
}
