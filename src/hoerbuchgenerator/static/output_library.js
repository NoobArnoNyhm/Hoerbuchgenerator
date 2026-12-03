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
    const ui = window.__hoerbuchgeneratorUi;
    const rows = new Map();
    let selected = null;
    let inFlight = null;
    let loadError = null;
    let deleteError = null;
    let loading = false;

    const word = (key) => ui.word(key, translations);

    function displayError(error) {
        const code = error.code ? word(`error.${error.code}`) : "";
        // Ein Schluessel, der als Wort zurueckkommt, ist kein Wort.
        return error.code && code !== `error.${error.code}` ? code : error.message;
    }

    function applyRowWords(row, file) {
        row.querySelector("audio").setAttribute(
            "aria-label",
            word("output.audio_aria_prefix") + " " + file.name,
        );
        const download = row.querySelector(".output-download");
        download.textContent = word("output.download");
        download.setAttribute("aria-label", file.name + word("output.download.aria_suffix"));
        const remove = row.querySelector(".output-remove");
        remove.textContent = word("output.delete");
        remove.setAttribute("aria-label", file.name + word("output.delete.aria_suffix"));
        const playbackError = row.querySelector(".output-error");
        if (playbackError.textContent) {
            playbackError.textContent = word("output.playback_error");
        }
    }

    function setLocale() {
        libraryRoot.querySelectorAll("[data-i18n-key]").forEach((element) => {
            if (element !== status) {
                element.textContent = word(element.dataset.i18nKey);
            }
        });
        status.textContent = loadError
            ? word("output.load_error") + displayError(loadError)
            : loading ? word("output.loading") : "";
        dialogError.textContent = deleteError
            ? word("output.delete_error") + displayError(deleteError)
            : "";
        for (const [row, file] of rows) {
            applyRowWords(row, file);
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
            playbackError.textContent = word("output.playback_error");
        });
        player.append(audio, playbackError);

        const download = document.createElement("a");
        download.className = "output-button output-download";
        download.href = file.url;
        download.download = file.name;

        const remove = document.createElement("button");
        remove.className = "output-button output-remove";
        remove.type = "button";
        remove.addEventListener("click", () => openDeleteDialog(rows.get(row)));

        row.append(name, player, download, remove);
        rows.set(row, file);
        applyRowWords(row, file);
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
        const retained = new Map(files.map((file) => [file.name, file]));
        for (const [row, file] of rows) {
            if (!retained.has(file.name)) {
                rows.delete(row);
                row.remove();
            } else {
                const current = retained.get(file.name);
                rows.set(row, current);
                if (current.url !== file.url) {
                    row.querySelector("audio").src = current.url;
                    row.querySelector(".output-download").href = current.url;
                }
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
        loading = true;
        loadError = null;
        status.textContent = word("output.loading");
        status.setAttribute("role", "status");
        empty.hidden = true;
        try {
            const result = await request(LIBRARY_URL);
            reconcile(result.files);
        } catch (error) {
            loadError = error;
            status.textContent = word("output.load_error") + displayError(error);
            status.setAttribute("role", "alert");
        } finally {
            loading = false;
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
        deleteError = null;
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
        deleteError = null;
        dialogError.textContent = "";
        try {
            await request(file.url, {
                method: "DELETE",
                headers: { "If-Match": `"${file.version}"` },
            });
            dialog.close();
            await refresh();
        } catch (error) {
            deleteError = error;
            confirmButton.disabled = false;
            dialogError.textContent = word("output.delete_error") + displayError(error);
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
