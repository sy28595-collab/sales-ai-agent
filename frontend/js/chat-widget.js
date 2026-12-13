
const API_BASE_URL = "http://127.0.0.1:8000";

const chatToggle = document.getElementById("chat-toggle");
const chatWindow = document.getElementById("chat-window");
const chatClose = document.getElementById("chat-close");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const chatMessages = document.getElementById("chat-messages");
const typingIndicator = document.getElementById("typing-indicator");
const sendButton = document.getElementById("send-button");

let sessionId = sessionStorage.getItem("sales_chat_session_id");


// Open and close chat window
chatToggle.addEventListener("click", () => {
    chatWindow.classList.toggle("open");

    if (chatWindow.classList.contains("open")) {
        messageInput.focus();
    }
});

chatClose.addEventListener("click", () => {
    chatWindow.classList.remove("open");
});


// Display a message in the chat
function addMessage(text, sender) {
    const message = document.createElement("div");
    message.classList.add("message");

    if (sender === "user") {
        message.classList.add("user-message");
    } else {
        message.classList.add("assistant-message");
    }

    const paragraph = document.createElement("p");
    paragraph.textContent = text;

    message.appendChild(paragraph);
    chatMessages.appendChild(message);

    chatMessages.scrollTop = chatMessages.scrollHeight;
}


// Create a new conversation
async function createConversation() {
    const response = await fetch(`${API_BASE_URL}/conversations/`, {
        method: "POST"
    });

    if (!response.ok) {
        throw new Error("Unable to start a conversation.");
    }

    const data = await response.json();

    sessionId = data.session_id;

    sessionStorage.setItem("sales_chat_session_id", sessionId);

    return sessionId;
}


// Send customer message
chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const message = messageInput.value.trim();

    if (!message) return;

    addMessage(message, "user");

    messageInput.value = "";
    sendButton.disabled = true;
    typingIndicator.hidden = false;

    try {
        if (!sessionId) {
            await createConversation();
        }

        const response = await fetch(
            `${API_BASE_URL}/conversations/${sessionId}/messages`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    message: message
                })
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Unable to get an AI response."
            );
        }

        addMessage(data.assistant_message, "assistant");

    } catch (error) {
        console.error("Chatbot Error:", error);

        addMessage(
            "Sorry, something went wrong. Please try again.",
            "assistant"
        );

    } finally {
        typingIndicator.hidden = true;
        sendButton.disabled = false;
        messageInput.focus();
    }
});
