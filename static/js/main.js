
// 1. Find the HTML elements we want to interact with.
const revealButton = document.querySelector('#reveal-button');
const warningSigns = document.querySelector('#warning-signs');
const emailExample = document.querySelector('#email-example');
const loginButtons = document.querySelectorAll('[data-login]');

// 2. Reveal or hide phishing warning signs.
revealButton.addEventListener('click', function () {
  const isExpanded = revealButton.getAttribute('aria-expanded') === 'true';
  const shouldShow = !isExpanded;

  warningSigns.hidden = !shouldShow;
  revealButton.setAttribute('aria-expanded', String(shouldShow));
  emailExample.classList.toggle('clues-visible', shouldShow);
  revealButton.textContent = shouldShow
    ? 'Hide warning signs −'
    : 'Reveal warning signs +';
});

// 3. Redirect visitors to the login page.
loginButtons.forEach(function (button) {
  button.addEventListener('click', function () {
    window.location.href = '/login';
  });
});
