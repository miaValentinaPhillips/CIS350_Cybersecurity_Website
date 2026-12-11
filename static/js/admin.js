// Add and Edit Scenario Function

// This function connects the HTML form directly to the Python backend
async function addScenario(event) {

    // Prevents the form from automatically refreshing page
    event.preventDefault();

    // Prevents the administrator from submitting twice
    const submitButton = document.getElementById("submit-button");

    if (submitButton.disabled) {
        return;
    }

    submitButton.disabled = true;

    try {

        // Retrieves the scenario ID when editing
        const scenarioId = document.getElementById(
            "editing-scenario-id"
        ).value;

        // Gets the information input by the administrator
        const question = document.getElementById("prompt").value;
        const explanation = document.getElementById("explanation").value;
        const module = document.getElementById("module").value;
        const correct = document.getElementById("correct-answer").value;

        // Retrieves all available answer options
        const answers = [
            document.getElementById("answer1"),
            document.getElementById("answer2"),
            ...document.querySelectorAll("#additional-answers input")
        ];

        // Organizes the information into the format needed by admin.py
        const scenario = {
            prompt: question.trim(),
            explanation: explanation.trim(),
            answer_options: answers.map((answer, index) => ({
                answer_text: answer.value.trim(),
                is_correct: Number(correct) === index + 1
            }))
        };

        // The module ID is only needed when adding a scenario
        if (!scenarioId) {
            scenario.module_id = Number(module);
        }

        // Determines whether to add or edit a scenario
        const endpoint = scenarioId
            ? "/api/admin/scenarios/" + scenarioId
            : "/api/admin/scenarios";

        const method = scenarioId ? "PUT" : "POST";

        // Fetch is used to send the scenario information to Python
        // Await waits for Python to respond
        // The CSRF token is included for security

        const response = await fetch(endpoint, {
            method: method,
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },

            // Converts the scenario information to JSON
            body: JSON.stringify(scenario)
        });

        const result = await response.json().catch(() => ({}));

        // Checks if the scenario was saved successfully
        if (response.ok && !response.redirected) {

            alert(
                scenarioId
                    ? "Scenario edited successfully!"
                    : "Scenario added successfully!"
            );

            // Refreshes the page to display the updated scenarios
            location.reload();

        } else {
            alert(result.error || "Unable to save scenario.");
        }

    } catch (error) {
        console.error(error);
        alert("Unable to connect to the server.");
    } finally {
        submitButton.disabled = false;
    }
}


// Add Answer Option Function

// Allows the administrators to add more than two answer options
function addAnswerOption(answerText = "") {

    const container = document.getElementById("additional-answers");
    const correctAnswer = document.getElementById("correct-answer");

    const answerNumber =
        container.querySelectorAll("input").length + 3;

    const label = document.createElement("label");
    label.htmlFor = "answer" + answerNumber;
    label.textContent = "Answer Option " + answerNumber + ": ";

    const input = document.createElement("input");
    input.type = "text";
    input.id = "answer" + answerNumber;
    input.value = answerText;
    input.required = true;

    container.appendChild(label);
    container.appendChild(input);
    container.appendChild(document.createElement("br"));
    container.appendChild(document.createElement("br"));

    // Adds the new answer to the correct answer dropdown
    const option = document.createElement("option");
    option.value = String(answerNumber);
    option.textContent = "Option " + answerNumber;

    correctAnswer.appendChild(option);
}


// Removes the last answer option function
function removeAnswerOption() {

    const container = document.getElementById(
        "additional-answers"
    );

    const correctAnswer = document.getElementById(
        "correct-answer"
    );

    const inputs = container.querySelectorAll("input");

    if (inputs.length === 0) {
        return;
    }

    const answerNumber = inputs.length + 2;

    if (correctAnswer.value === String(answerNumber)) {
        correctAnswer.value = "1";
    }

    correctAnswer.remove(correctAnswer.options.length - 1);

    // Removes the label, input, and two line breaks
    for (let index = 0; index < 4; index++) {
        container.lastElementChild.remove();
    }
}


// Edit Scenario Function

// Retrieves an existing scenario and fills in the form
async function editScenario(id) {

    try {

        const response = await fetch(
            "/api/admin/scenarios/" + id
        );

        if (!response.ok || response.redirected) {
            alert("Unable to retrieve scenario.");
            return;
        }

        const scenario = await response.json();

        // Resets the form before loading existing information
        cancelEdit();

        // Stores the ID of the scenario being edited
        document.getElementById("editing-scenario-id").value =
            scenario.scenario_id;

        // Fills the form with existing scenario information
        document.getElementById("module").value =
            scenario.module_id;

        document.getElementById("prompt").value =
            scenario.prompt;

        document.getElementById("explanation").value =
            scenario.explanation;

        // Loads the existing answer options
        scenario.answer_options.forEach((answer, index) => {

            if (index < 2) {
                document.getElementById(
                    "answer" + (index + 1)
                ).value = answer.answer_text;

            } else {
                addAnswerOption(answer.answer_text);
            }

            if (answer.is_correct) {
                document.getElementById("correct-answer").value =
                    String(index + 1);
            }
        });

        // Prevents moving the scenario to another module
        document.getElementById("module").disabled = true;

        // Updates the form when editing
        document.getElementById("form-heading").textContent =
            "Edit Training Scenario";

        document.getElementById("submit-button").textContent =
            "Save Changes";

        document.getElementById("cancel-edit").hidden = false;

        // Scrolls to the editing form
        document.getElementById("add-scenario-form").scrollIntoView({
            behavior: "smooth"
        });

    } catch (error) {
        console.error(error);
        alert("Unable to retrieve scenario information.");
    }
}


// Cancel Edit Function

// Resets the form and returns to adding scenarios
function cancelEdit() {

    document.getElementById("add-scenario-form").reset();

    document.getElementById("editing-scenario-id").value = "";

    document.getElementById("additional-answers").replaceChildren();

    const correctAnswer = document.getElementById("correct-answer");

    while (correctAnswer.options.length > 2) {
        correctAnswer.remove(2);
    }

    correctAnswer.value = "1";

    document.getElementById("module").disabled = false;

    document.getElementById("form-heading").textContent =
        "Add Training Scenario";

    document.getElementById("submit-button").textContent =
        "Add Scenario";

    document.getElementById("cancel-edit").hidden = true;
}


// Delete Scenario Function
async function deleteScenario(id) {

    // Asks the administrator to confirm deletion of the scenario
    if (confirm("Are you sure you want to delete this scenario?")) {

        try {

            // Sends the scenario ID to Python backend
            let response = await fetch("/api/admin/scenarios/" + id, {
                method: "DELETE",
                headers: {
                    "X-CSRFToken": document.querySelector(
                        'meta[name="csrf-token"]'
                    ).content
                }
            });

            // Checks if the scenario was deleted successfully
            if (response.ok && !response.redirected) {
                alert("Scenario deleted successfully!");
                location.reload();

            } else {
                const result = await response.json().catch(() => ({}));

                alert(result.error || "Unable to delete scenario.");
            }

        } catch (error) {
            console.error(error);
            alert("Unable to connect to the server.");
        }
    }
}
