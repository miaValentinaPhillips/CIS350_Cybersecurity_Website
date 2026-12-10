const trainingApp = document.getElementById("training-app");
const { nextUrl, answerUrl } = trainingApp.dataset;
const el = id => document.getElementById(id);
let scenarioId;

/** Displays a recoverable attempt error and focuses the recovery control.
 * @param {Error} error The request failure.
 */
function showError(error) {
  el("status").textContent = error.message;
  el("reload").hidden = false;
  el("reload").focus();
}

/** Displays the completion percentage saved by the server.
 * @param {number} percent Percent of the module completed.
 */
function showProgress(percent) {
  el("progress-panel").hidden = false;
  el("progress").value = percent;
  el("progress-label").textContent = percent + "% of this module completed";
}

/** Displays the final result and links for a completed attempt.
 * @param {number} score Saved score as a percentage.
 */
function showScore(score) {
  showProgress(100);
  el("score").textContent = "Module complete · Final score: " + score + "%";
  el("score").hidden = false;
  el("next").hidden = true;
  el("completion-actions").hidden = false;
}

/** Loads the first unanswered question or restores a completed attempt.
 * @return {Promise<void>}
 */
async function loadQuestion() {
  el("completion-actions").hidden = true;
  el("progress-panel").hidden = true;
  el("question").hidden = true;
  el("feedback").hidden = true;
  el("reload").hidden = true;
  el("status").textContent = "Loading your question…";
  try {
    const question = await trainingRequest(nextUrl);
    el("status").textContent = "";
    if (question.is_complete) {
      el("feedback").classList.remove("incorrect");
      el("verdict").textContent = "Training complete";
      el("explanation").textContent = "Your score has been saved.";
      showScore(question.score);
      el("feedback").hidden = false;
      el("verdict").focus();
      return;
    }
    showProgress(question.progress);
    scenarioId = question.scenario_id;
    el("prompt").textContent = question.prompt;
    el("options").replaceChildren();
    for (const answer of question.answer_options) {
      const label = document.createElement("label");
      label.className = "choice";
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "answer";
      radio.value = answer.answer_id;
      radio.required = true;
      label.append(radio, document.createTextNode(answer.answer_text));
      el("options").append(label);
    }
    el("choices").disabled = false;
    el("submit").disabled = false;
    el("submit").textContent = "Submit answer";
    el("question").hidden = false;
    el("prompt").focus();
  } catch (error) {
    showError(error);
  }
}

/** Submits the selected answer and displays the server’s feedback.
 * @param {SubmitEvent} event The question form submission.
 */
async function submitAnswer(event) {
  event.preventDefault();
  const selected = el("choices").querySelector("input:checked");
  if (!selected || el("submit").disabled) return;
  el("choices").disabled = true;
  el("submit").disabled = true;
  el("submit").textContent = "Saving…";
  try {
    const result = await trainingRequest(answerUrl, {
      scenario_id: scenarioId,
      selected_answer_id: Number(selected.value)
    });

    el("submit").textContent = "Answer saved";
    el("verdict").textContent = result.is_correct ? "Correct answer" : "Incorrect answer";
    el("feedback").classList.toggle("incorrect", !result.is_correct);
    el("explanation").textContent = result.explanation;
    showProgress(result.progress);
    el("score").hidden = true;
    el("next").hidden = result.is_complete;
    if (result.is_complete) showScore(result.score);
    el("feedback").hidden = false;
    el("verdict").focus();
  } catch (error) {
    // The server may have saved the answer even when the response was lost.
    el("submit").textContent = "Save unconfirmed";
    showError(error);
  }
}

/** Looks up a public URL only when the learner submits the optional form.
 * @param {SubmitEvent} event The reputation form submission.
 */
async function checkUrl(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  if (button.disabled) return;
  button.disabled = true;
  el("url-result").textContent = "Checking URL…";
  try {
    const report = await trainingRequest(form.action, { url: el("url-input").value.trim() });
    el("url-result").textContent = report.classification + ": " + report.recommendation;
  } catch (error) {
    el("url-result").textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

el("question").addEventListener("submit", submitAnswer);
el("url-check")?.addEventListener("submit", checkUrl);
el("reload").addEventListener("click", loadQuestion);
el("next").addEventListener("click", loadQuestion);
document.addEventListener("DOMContentLoaded", loadQuestion, { once: true });
