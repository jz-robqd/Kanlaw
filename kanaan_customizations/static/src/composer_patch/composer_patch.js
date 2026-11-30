import { Composer } from "@mail/core/common/composer";
import { patch } from "@web/core/utils/patch";

patch(Composer.prototype, {
    onFocusin(ev) {
        if (!ev || typeof ev.stopPropagation !== "function") {
            ev = { stopPropagation() {} };
        }
        return super.onFocusin(ev);
    },
    onFocusout(ev) {
        if (!ev) {
            ev = {};
        }
        return super.onFocusout(ev);
    },
});
