/* Public gift voucher page: pick an amount, pay on Stripe's page, the voucher code arrives by email. */
const formNode = document.querySelector("#gift");
if (new URLSearchParams(location.search).get("done")) document.querySelector("#done").hidden = false;
if (formNode) {
  const amount = formNode.querySelector('[name="amount"]');
  formNode.querySelectorAll("[data-amount]").forEach((button) => button.addEventListener("click", () => {
    amount.value = String(Number(button.dataset.amount) / 100);
    formNode.querySelectorAll("[data-amount]").forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
  }));
  formNode.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(formNode));
    const body = {amount_cents: Math.round(Number(data.amount) * 100), buyer_name: data.buyer_name, buyer_email: data.buyer_email,
      recipient_name: data.recipient_name || "", recipient_email: data.recipient_email || "", message: data.message || ""};
    const error = document.querySelector("#err");
    error.textContent = "";
    try {
      const response = await fetch("/api/public/vouchers/checkout", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Error");
      location.assign(result.url);
    } catch (err) { error.textContent = err.message; }
  });
}
