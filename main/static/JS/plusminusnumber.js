document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".btn-number").forEach(function (button) {
    button.addEventListener("click", function () {
      var input = document.querySelector(
        "input[name='" + button.getAttribute("data-field") + "']"
      );
      if (!input) return;

      var value = parseInt(input.value, 10) || 1;
      var min = parseInt(input.min, 10);
      var max = parseInt(input.max, 10);

      if (button.getAttribute("data-type") === "minus" && (!min || value > min)) {
        input.value = value - 1;
      }
      if (button.getAttribute("data-type") === "plus" && (!max || value < max)) {
        input.value = value + 1;
      }
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });
});