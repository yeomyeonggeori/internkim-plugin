window.drawKitIcons = () => {
  document.querySelectorAll("[data-icon]").forEach((host) => {
    const name = host.getAttribute("data-icon").trim();
    const markup = (window.deckKitIcons || {})[name];
    if (!markup || host.querySelector("svg")) return;
    host.classList.add("kit-icon");
    host.innerHTML = markup;
    host.setAttribute("data-native-icon", name);
  });
};
