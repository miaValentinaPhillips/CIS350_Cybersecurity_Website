
/**
 * Adds a new training scenario or updates an existing scenario.
 *
 * @param {!Event} event The scenario form submission event.
 * @return {!Promise<void>}
 */
async function addScenario(event) {
  event.preventDefault();

  const submitButton = document.getElementById('submit-button');

  if (submitButton.disabled) {
    return;
  }

  submitButton.disabled = true;

  try {
    const scenarioId = document.getElementById(
        'editing-scenario-id').value;

    const question = document.getElementById('prompt').value;
    const explanation = document.getElementById('explanation').value;
    const moduleId = document.getElementById('module').value;
    const correct = document.getElementById('correct-answer').value;

    const answers = [
      document.getElementById('answer1'),
      document.getElementById('answer2'),
      ...document.querySelectorAll('#additional-answers input'),
    ];

    const scenario = {
      prompt: question.trim(),
      explanation: explanation.trim(),
      answer_options: answers.map((answer, index) => ({
        answer_text: answer.value.trim(),
        is_correct: Number(correct) === index + 1,
      })),
    };

    // The module ID is only required when creating a scenario.
    if (!scenarioId) {
      scenario.module_id = Number(moduleId);
    }

    const endpoint = scenarioId
      ? '/api/admin/scenarios/' + scenarioId
      : '/api/admin/scenarios';

    const method = scenarioId ? 'PUT' : 'POST';

    const response = await fetch(endpoint, {
      method: method,
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'X-CSRFToken': document.querySelector(
            'meta[name="csrf-token"]').content,
      },
      body: JSON.stringify(scenario),
    });

    if (response.redirected || response.status === 401) {
      alert('Your session has expired. Please sign in again.');
      return;
    }

    if (response.status === 403) {
      alert('You do not have permission to manage scenarios.');
      return;
    }

    const result = await response.json().catch(() => ({}));

    if (response.ok) {
      alert(
          scenarioId
            ? 'Scenario edited successfully!'
            : 'Scenario added successfully!');

      location.reload();
    } else {
      alert(result.error || 'Unable to save scenario.');
    }
  } catch (error) {
    console.error('Unable to save scenario:', error);
    alert('Unable to connect to the server.');
  } finally {
    submitButton.disabled = false;
  }
}


/**
 * Adds another answer option to the scenario form.
 *
 * @param {string=} answerText The initial answer text.
 */
function addAnswerOption(answerText = '') {
  const container = document.getElementById('additional-answers');
  const correctAnswer = document.getElementById('correct-answer');

  const answerNumber = container.querySelectorAll('input').length + 3;

  const field = document.createElement('div');
  field.className = 'admin-form-field';

  const label = document.createElement('label');
  label.htmlFor = 'answer' + answerNumber;
  label.textContent = 'Answer Option ' + answerNumber + ':';

  const input = document.createElement('input');
  input.type = 'text';
  input.id = 'answer' + answerNumber;
  input.value = answerText;
  input.required = true;

  field.appendChild(label);
  field.appendChild(input);
  container.appendChild(field);

  // Add the new answer to the correct-answer dropdown.
  const option = document.createElement('option');
  option.value = String(answerNumber);
  option.textContent = 'Option ' + answerNumber;

  correctAnswer.appendChild(option);
}


/**
 * Removes the last additional answer option.
 *
 * The currently correct answer cannot be removed until another
 * answer has been selected as correct.
 */
function removeAnswerOption() {
  const container = document.getElementById('additional-answers');
  const correctAnswer = document.getElementById('correct-answer');

  const inputs = container.querySelectorAll('input');

  if (inputs.length === 0) {
    return;
  }

  const answerNumber = inputs.length + 2;

  if (correctAnswer.value === String(answerNumber)) {
    alert(
        'Please select another correct answer before removing ' +
        'this option.');
    return;
  }

  correctAnswer.remove(correctAnswer.options.length - 1);

  container.lastElementChild.remove();
}


/**
 * Retrieves an existing scenario and populates the editing form.
 *
 * @param {number} id The scenario identifier.
 * @return {!Promise<void>}
 */
async function editScenario(id) {
  try {
    const response = await fetch('/api/admin/scenarios/' + id, {
      headers: {
        'Accept': 'application/json',
      },
    });

    if (response.redirected || response.status === 401) {
      alert('Your session has expired. Please sign in again.');
      return;
    }

    if (response.status === 403) {
      alert('You do not have permission to manage scenarios.');
      return;
    }

    if (!response.ok) {
      const result = await response.json().catch(() => ({}));

      alert(result.error || 'Unable to retrieve scenario.');
      return;
    }

    const scenario = await response.json();

    // Reset the form before loading the existing scenario.
    cancelEdit();

    document.getElementById('editing-scenario-id').value =
        scenario.scenario_id;

    document.getElementById('module').value =
        scenario.module_id;

    document.getElementById('prompt').value =
        scenario.prompt;

    document.getElementById('explanation').value =
        scenario.explanation;

    // Populate the existing answer options.
    scenario.answer_options.forEach((answer, index) => {
      if (index < 2) {
        document.getElementById('answer' + (index + 1)).value =
            answer.answer_text;
      } else {
        addAnswerOption(answer.answer_text);
      }

      if (answer.is_correct) {
        document.getElementById('correct-answer').value =
            String(index + 1);
      }
    });

    // Prevent moving an existing scenario to another module.
    document.getElementById('module').disabled = true;

    document.getElementById('form-heading').textContent =
        'Edit Training Scenario';

    document.getElementById('submit-button').textContent =
        'Save Changes';

    document.getElementById('cancel-edit').hidden = false;

    document.getElementById('add-scenario-form').scrollIntoView({
      behavior: 'smooth',
    });

    document.getElementById('prompt').focus();
  } catch (error) {
    console.error('Unable to retrieve scenario:', error);
    alert('Unable to retrieve scenario information.');
  }
}


/**
 * Resets the scenario form and exits editing mode.
 */
function cancelEdit() {
  document.getElementById('add-scenario-form').reset();

  document.getElementById('editing-scenario-id').value = '';

  document.getElementById('additional-answers').replaceChildren();

  const correctAnswer = document.getElementById('correct-answer');

  while (correctAnswer.options.length > 2) {
    correctAnswer.remove(2);
  }

  correctAnswer.value = '1';

  document.getElementById('module').disabled = false;

  document.getElementById('form-heading').textContent =
      'Add Training Scenario';

  document.getElementById('submit-button').textContent =
      'Add Scenario';

  document.getElementById('cancel-edit').hidden = true;
}


/**
 * Requests confirmation and deletes an existing training scenario.
 *
 * @param {number} id The scenario identifier.
 * @return {!Promise<void>}
 */
async function deleteScenario(id) {
  if (!confirm('Are you sure you want to delete this scenario?')) {
    return;
  }

  try {
    const response = await fetch('/api/admin/scenarios/' + id, {
      method: 'DELETE',
      headers: {
        'Accept': 'application/json',
        'X-CSRFToken': document.querySelector(
            'meta[name="csrf-token"]').content,
      },
    });

    if (response.redirected || response.status === 401) {
      alert('Your session has expired. Please sign in again.');
      return;
    }

    if (response.status === 403) {
      alert('You do not have permission to manage scenarios.');
      return;
    }

    if (response.ok) {
      alert('Scenario deleted successfully!');
      location.reload();
    } else {
      const result = await response.json().catch(() => ({}));

      alert(result.error || 'Unable to delete scenario.');
    }
  } catch (error) {
    console.error('Unable to delete scenario:', error);
    alert('Unable to connect to the server.');
  }
}

