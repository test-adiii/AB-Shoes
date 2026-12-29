const imageInput = document.querySelector("#images");
const imagePreview = document.querySelector("#image-preview");

if (imageInput && imagePreview) {
  imageInput.addEventListener("change", () => {
    const files = [...(imageInput.files || [])];
    if (!files.length) return;
    if (files.length > 12) {
      imageInput.setCustomValidity("Upload no more than 12 images.");
      imageInput.reportValidity();
      imageInput.value = "";
      return;
    }
    const oversized = files.find((file) => file.size > 5 * 1024 * 1024);
    if (oversized) {
      imageInput.setCustomValidity("Each image must be 5 MB or smaller.");
      imageInput.reportValidity();
      imageInput.value = "";
      return;
    }
    imageInput.setCustomValidity("");
    imagePreview.querySelectorAll(".new-preview").forEach((item) => item.remove());
    files.forEach((file) => {
      const reader = new FileReader();
      reader.addEventListener("load", () => {
        const item = document.createElement("div");
        item.className = "new-preview";
        const img = document.createElement("img");
        img.src = String(reader.result);
        img.alt = "New product image preview";
        item.append(img);
        imagePreview.append(item);
      });
      reader.readAsDataURL(file);
    });
  });
}
