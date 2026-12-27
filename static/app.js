function showToast(message) {
  var box = document.getElementById("toast-box");
  if (!box) return;
  var t = document.createElement("div");
  t.className = "toast-msg";
  t.textContent = message;
  box.appendChild(t);
  setTimeout(function () {
    t.classList.add("hide");
    setTimeout(function () { t.remove(); }, 300);
  }, 2500);
}

function updateCartBadge(count) {
  var badge = document.getElementById("cart-count");
  if (!badge) return;
  badge.textContent = count;
  badge.classList.toggle("d-none", count === 0);
}

function sendQty(url, qty) {
  var body = new FormData();
  body.append("qty", qty);
  return fetch(url, { method: "POST", body: body }).then(function (r) { return r.json(); });
}

document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".item-controls").forEach(function (box) {
    var url = box.dataset.url;
    var name = box.dataset.name;
    var qty = parseInt(box.dataset.qty, 10) || 0;
    var addBtn = box.querySelector(".add-btn");
    var stepper = box.querySelector(".stepper");
    var qtyLabel = box.querySelector(".qty");

    function render() {
      addBtn.classList.toggle("d-none", qty > 0);
      stepper.classList.toggle("d-none", qty === 0);
      qtyLabel.textContent = qty;
    }

    function change(newQty) {
      sendQty(url, newQty).then(function (data) {
        if (!data.ok) { showToast(data.message || "Something went wrong."); return; }
        var increased = data.qty > qty;
        qty = data.qty;
        render();
        updateCartBadge(data.cart_count);
        if (data.message) showToast(data.message);
        else if (qty === 0) showToast(name + " removed from cart");
        else if (increased) showToast(name + " added to cart");
      }).catch(function () { showToast("Could not update the cart. Please try again."); });
    }

    addBtn.addEventListener("click", function () { change(1); });
    box.querySelector(".plus").addEventListener("click", function () { change(qty + 1); });
    box.querySelector(".minus").addEventListener("click", function () { change(qty - 1); });
    render();
  });
});