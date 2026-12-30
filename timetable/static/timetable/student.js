import {$, dismissOnBackdrop} from "./ui.js";

const catalog = JSON.parse($("student-catalog").textContent);
const fields = [...$("student-search").querySelectorAll("select")];
for (const field of fields) field.addEventListener("change", updateOptions);

function updateOptions() {
    let eligible = catalog;
    for (const field of fields) {
        const previous = field.value;
        const values = [...new Set(eligible.map((scope) => scope[field.name]))]
            .sort((a,b) => a.localeCompare(b, undefined, {numeric:true}));
        field.replaceChildren(new Option("Any", ""), ...values.map((value) => new Option(value, value)));
        field.value = values.includes(previous) ? previous : "";
        if (field.value) eligible = eligible.filter((scope) => scope[field.name] === field.value);
    }
}
updateOptions();

const preview = $("student-preview");
const printOptions = $("student-print-options");
dismissOnBackdrop(preview);
dismissOnBackdrop(printOptions);

function openPreview(result) {
    $("student-preview-title").textContent = result.querySelector(".student-title").textContent;
    $("student-preview-scope").textContent = result.querySelector(".student-scope").textContent;
    $("student-preview-grid").replaceChildren(result.querySelector(".viewer-scroll").cloneNode(true));
    $("student-export").href = result.querySelector("[data-student-pdf]").href;
    preview.showModal();
}

for (const result of document.querySelectorAll(".student-result")) {
    const launch = result.querySelector("[data-student-open]");
    launch.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        openPreview(result);
    });
    const print = result.querySelector("[data-student-print]");
    print.hidden = false;
    print.addEventListener("click", () => {
        openPreview(result);
        printOptions.showModal();
    });
}
$("student-preview-close").onclick = () => preview.close();
$("student-preview-print").onclick = () => printOptions.showModal();
$("student-print-close").onclick = () => printOptions.close();
$("student-export").addEventListener("click", () => printOptions.close());
$("student-printer").onclick = () => {
    printOptions.close();
    document.body.classList.add("print-student-view");
    window.print();
};
window.addEventListener("afterprint", () => document.body.classList.remove("print-student-view"));
preview.addEventListener("close", () => document.body.classList.remove("print-student-view"));
