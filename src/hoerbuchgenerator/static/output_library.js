const LIBRARY_URL = "/api/v1/output";
const root = document.querySelector("#output-library");
let currentLibrary = null;

const localeObserver = new MutationObserver(() => currentLibrary?.setLocale());
localeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

function createLibrary(libraryRoot) {
    const list = libraryRoot.querySelector(".output-list");
    const status = libraryRoot.querySelector(".output-status");
    const empty = libraryRoot.querySelector(".output-empty");
    const dialog = libraryRoot.querySelector("dialog");
    const dialogName = libraryRoot.querySelector(".output-delete-name");
    const dialogError = libraryRoot.querySelector(".output-dialog-error");
    const cancelButton = libraryRoot.querySelector(".output-cancel");
    const confirmButton = libraryRoot.querySelector(".output-confirm");
    const translations = JSON.parse(libraryRoot.dataset.translations);
    const rows = new Map();
    let locale = "de";
    let selected = null;
    let inFlight = null;

    function translate(key) {
        return translations[locale][key] ?? key;
    }

    function displayError(error) {
        return error.code && translations[locale][`error.${error.code}`]
            ? translate(`error.${error.code}`)
            : error.message;
    }

    function applyRowLocale(row, file) {
        row.querySelector("audio").setAttribute(
            "aria-label",
            translate("output.audio_aria_prefix") + file.name,
        );
        const download = row.querySelector(".output-download");
        download.textContent = translate("output.download");
        download.setAttribute("aria-label", file.name + translate("output.download.aria_suffix"));
        const remove = row.querySelector(".output-remove");
        remove.textContent = translate("output.delete");
        remove.setAttribute("aria-label", file.name + translate("output.delete.aria_suffix"));
        const playbackError = row.querySelector(".output-error");
        if (playbackError.textContent) {
            playbackError.textContent = translate("output.playback_error");
        }
    }

    function setLocale() {
        locale = document.documentElement.lang === "en" ? "en" : "de";
        libraryRoot.querySelectorAll("[data-i18n-key]").forEach((element) => {
            element.textContent = translate(element.dataset.i18nKey);
        });
        for (const [row, file] of rows) {
            applyRowLocale(row, file);
        }
        libraryRoot.style.visibility = "visible";
    }

    function createRow(file) {
        const row = document.createElement("article");
        row.className = "output-row";
        row.dataset.name = file.name;

        const name = document.createElement("strong");
        name.className = "output-name";
        name.textContent = file.name;

        const player = document.createElement("div");
        player.className = "output-player";
        const audio = document.createElement("audio");
        audio.controls = true;
        audio.preload = "none";
        audio.src = file.url;
        const playbackError = document.createElement("span");
        playbackError.className = "output-error";
        playbackError.setAttribute("role", "alert");
        audio.addEventListener("error", () => {
            playbackError.textContent = translate("output.playback_error");
        });
        player.append(audio, playbackError);

        const download = document.createElement("a");
        download.className = "output-button output-download";
        download.href = file.url;
        download.download = file.name;

        const remove = document.createElement("button");
        remove.className = "output-button output-remove";
        remove.type = "button";
        remove.addEventListener("click", () => openDeleteDialog(file));

        row.append(name, player, download, remove);
        rows.set(row, file);
        applyRowLocale(row, file);
        return row;
    }

    async function request(url, options) {
        const response = await fetch(url, options);
        if (!response.ok) {
            let detail = {};
            try {
                detail = await response.json();
            } catch {
                detail = {};
            }
            const error = new Error(detail.detail?.message || `HTTP ${response.status}`);
            error.code = detail.detail?.code;
            throw error;
        }
        return response.status === 204 ? null : response.json();
    }

    function reconcile(files) {
        const retained = new Set(files.map((file) => file.name));
        for (const [row, file] of rows) {
            if (!retained.has(file.name)) {
                rows.delete(row);
                row.remove();
            }
        }
        const existing = new Set(Array.from(rows.values(), (file) => file.name));
        files.forEach((file) => {
            if (!existing.has(file.name)) {
                list.append(createRow(file));
            }
        });
        empty.hidden = files.length > 0;
        status.textContent = "";
    }

    async function update() {
        status.textContent = translate("output.loading");
        status.setAttribute("role", "status");
        empty.hidden = true;
        try {
            const result = await request(LIBRARY_URL);
            reconcile(result.files);
        } catch (error) {
            status.textContent = translate("output.load_error") + displayError(error);
            status.setAttribute("role", "alert");
        }
    }

    async function refresh() {
        if (inFlight) {
            await inFlight;
        }
        inFlight = update();
        try {
            await inFlight;
        } finally {
            inFlight = null;
        }
    }

    function openDeleteDialog(file) {
        selected = file;
        dialogName.textContent = file.name;
        dialogError.textContent = "";
        confirmButton.disabled = false;
        dialog.showModal();
        cancelButton.focus();
    }

    cancelButton.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });
    dialog.addEventListener("close", () => {
        selected = null;
        confirmButton.disabled = false;
    });
    confirmButton.addEventListener("click", async () => {
        if (!selected || confirmButton.disabled) {
            return;
        }
        const file = selected;
        confirmButton.disabled = true;
        dialogError.textContent = "";
        try {
            await request(file.url, {
                method: "DELETE",
                headers: { "If-Match": `"${file.etag}"` },
            });
            dialog.close();
            await refresh();
        } catch (error) {
            confirmButton.disabled = false;
            dialogError.textContent = translate("output.delete_error") + displayError(error);
        }
    });

    setLocale();
    return { refresh, setLocale };
}

export async function refresh() {
    if (!root) {
        return;
    }
    currentLibrary ??= createLibrary(root);
    await currentLibrary.refresh();
}
