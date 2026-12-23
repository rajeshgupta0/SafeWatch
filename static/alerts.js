async function save(card, status) {
  const body = new FormData();
  body.set("status", status);
  body.set("note", card.querySelector("[name=note]").value);
  const answer = await fetch(`/alerts/${card.dataset.id}`, { method: "POST", body });
  if (!answer.ok) {
    alert("This review was not saved. Reload the page and try again.");
    return;
  }
  card.dataset.status = status;
  for (const button of card.querySelectorAll(".judge button")) {
    button.setAttribute("aria-pressed", String(button.value === status));
  }
}

for (const card of document.querySelectorAll(".card")) {
  card.addEventListener("click", (event) => {
    const button = event.target.closest(".judge button");
    if (!button) return;
    // clicking the same answer again takes it back
    save(card, card.dataset.status === button.value ? "new" : button.value);
  });
  card.querySelector("[name=note]").addEventListener("change", () => save(card, card.dataset.status));
}
