/** @odoo-module **/

import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { Component, onWillDestroy, useState } from "@odoo/owl";

const imageExtensions = new Set(["jpg", "jpeg", "png", "webp", "gif", "bmp"]);

class ImageUploadError extends Error {}

class StorefrontImageUpload extends Component {
    static template = "ab_ecommerce_storefront.ImageSyncUpload";
    static props = { ...standardWidgetProps };

    setup() {
        this.action = useService("action");
        this.state = useState({ uploading: false, progress: 0, error: "" });
        this.disposed = false;
        this.uploadRequest = null;
        onWillDestroy(() => {
            this.disposed = true;
            this.uploadRequest?.abort();
        });
    }

    get mode() {
        return this.props.record.data.source_mode;
    }

    get hasSelection() {
        const data = this.props.record.data;
        return data.upload_ready && data.upload_source_mode === this.mode;
    }

    pickImages() {
        const picker = document.createElement("input");
        picker.type = "file";
        if (this.mode === "folder") {
            if (!("webkitdirectory" in picker)) {
                this.state.error = _t("Folder selection is unavailable in this browser. Choose a ZIP file instead.");
                return;
            }
            picker.webkitdirectory = true;
            picker.multiple = true;
        } else {
            picker.accept = ".zip,application/zip";
        }
        picker.addEventListener("change", () => this.uploadSelection([...picker.files]));
        picker.click();
    }

    async uploadSelection(files) {
        if (this.disposed || this.state.uploading || !files.length) {
            return;
        }
        const images = this.mode === "folder"
            ? files.filter((file) => imageExtensions.has(file.name.split(".").pop().toLowerCase()))
            : files;
        if (!images.length) {
            this.state.error = _t("No supported image files were selected.");
            return;
        }
        this.state.uploading = true;
        this.state.progress = 0;
        this.state.error = "";
        try {
            if (!(await this.props.record.save())) {
                throw new ImageUploadError(_t("Save the image source before uploading."));
            }
            if (this.disposed) {
                return;
            }
            const name = this.mode === "folder"
                ? images[0].webkitRelativePath.split("/")[0]
                : images[0].name;
            await this.send("start", { source_mode: this.mode, upload_name: name });
            if (this.mode === "zip") {
                await this.send("zip", {}, [images[0]], images[0].size, 0, images[0].size);
            } else {
                const total = images.reduce((sum, file) => sum + file.size, 0);
                let sent = 0;
                let batch = [];
                let batchBytes = 0;
                for (const file of images) {
                    if (batch.length && (batch.length >= 10 || batchBytes + file.size > 20 * 1024 * 1024)) {
                        await this.send("folder", {}, batch, total, sent, batchBytes);
                        sent += batchBytes;
                        batch = [];
                        batchBytes = 0;
                    }
                    batch.push(file);
                    batchBytes += file.size;
                }
                if (batch.length) {
                    await this.send("folder", {}, batch, total, sent, batchBytes);
                }
            }
            const result = await this.send("finish");
            if (this.disposed) {
                return;
            }
            this.state.progress = 100;
            if (result.batch_action) {
                await this.action.doAction(result.batch_action);
            } else {
                await this.props.record.load();
            }
        } catch (error) {
            if (!this.disposed) {
                this.state.error = error instanceof ImageUploadError
                    ? error.message
                    : _t("Image upload failed.");
            }
        } finally {
            if (!this.disposed) {
                this.state.uploading = false;
            }
        }
    }

    send(operation, values = {}, files = [], total = 0, sent = 0, batchBytes = 0) {
        if (this.disposed) {
            return Promise.reject(new DOMException("", "AbortError"));
        }
        const data = new FormData();
        data.append("csrf_token", odoo.csrf_token);
        data.append("wizard_id", this.props.record.resId);
        data.append("operation", operation);
        for (const [key, value] of Object.entries(values)) {
            data.append(key, value);
        }
        for (const file of files) {
            data.append(operation === "zip" ? "file" : "files", file);
            if (operation === "folder") {
                data.append("paths", file.webkitRelativePath || file.name);
            }
        }
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            this.uploadRequest = xhr;
            xhr.open("POST", "/ab_storefront/image_sync/upload");
            xhr.responseType = "json";
            xhr.upload.onprogress = (event) => {
                if (!this.disposed && event.lengthComputable && total) {
                    this.state.progress = Math.min(99, Math.round(100 * (sent + batchBytes * event.loaded / event.total) / total));
                }
            };
            xhr.onabort = () => reject(new DOMException("", "AbortError"));
            xhr.onloadend = () => {
                if (this.uploadRequest === xhr) {
                    this.uploadRequest = null;
                }
            };
            xhr.onload = () => {
                if (xhr.status >= 200 && xhr.status < 300 && !xhr.response?.error) {
                    resolve(xhr.response);
                } else {
                    reject(new ImageUploadError(xhr.response?.error || _t("Image upload failed.")));
                }
            };
            xhr.onerror = () => reject(new ImageUploadError(_t("Image upload failed. Check your connection and try again.")));
            xhr.send(data);
        });
    }
}

registry.category("view_widgets").add("ab_storefront_image_upload", { component: StorefrontImageUpload });
