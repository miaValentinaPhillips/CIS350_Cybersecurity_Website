/**
 * Builds the review list from the learner's saved incorrect answers.
 *
 * @param {!Array<!Object>} answers Incorrect answers returned by
 *     the results endpoint.
 * @return {!HTMLOListElement} List of questions, answers,
 *     and explanations.
 */
function buildAnswerList(answers) {
  const list = document.createElement('ol');

  for (const answer of answers) {
    const item = document.createElement('li');

    const question = document.createElement('strong');
    question.textContent = answer.prompt;

    item.append(question);

    const fields = [
      ['Your answer', answer.selected_answer],
      ['Correct answer', answer.correct_answer],
      ['Explanation', answer.explanation],
    ];

    for (const [label, text] of fields) {
      if (!text) {
        continue;
      }

      const line = document.createElement('p');

      line.textContent = label + ': ' + text;

      item.append(line);
    }

    list.append(item);
  }

  return list;
}


/**
 * Loads missed answers when a learner opens an attempt's review.
 *
 * Successful results are retained, and failed requests can be retried.
 *
 * @param {!HTMLDetailsElement} details The review element for
 *     one completed training attempt.
 */
function enableAnswerReview(details) {
  const review = details.querySelector('.review');
  const status = review.querySelector('output');

  let loading = false;
  let loaded = false;

  details.addEventListener('toggle', async () => {
    if (!details.open || loading || loaded) {
      return;
    }

    loading = true;

    status.textContent = 'Loading missed questions…';

    try {
      const answers = await trainingRequest(details.dataset.url);

      if (answers.length) {
        review.append(buildAnswerList(answers));
      }

      status.textContent = answers.length
        ? ''
        : 'No missed questions for this attempt.';

      loaded = true;
    } catch (error) {
      status.textContent =
          error.message + ' Close and reopen to try again.';
    } finally {
      loading = false;
    }
  });
}


// Initialize incorrect-answer review controls.
for (const details of document.querySelectorAll('details[data-url]')) {
  enableAnswerReview(details);
}
