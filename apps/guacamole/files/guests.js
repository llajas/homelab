// Guacamole recreates the home view on navigation. Refresh on every mount.
if (!customElements.get("kubevirt-guests")) {
    customElements.define("kubevirt-guests", class extends HTMLElement {
        async connectedCallback() {
            this.textContent = "Loading KubeVirt guests…";
            try {
                const response = await fetch("/kubevirt/guests", {
                    cache: "no-store", redirect: "error", signal: AbortSignal.timeout(8000)
                });
                if (!response.ok) throw Error();
                const guests = await response.json();
                this.textContent = guests.length ? "" : "No published KubeVirt guests.";
                for (const guest of guests) {
                    const row = document.createElement("p");
                    const title = document.createElement("strong");
                    title.textContent = guest.name;
                    row.append(title);
                    if (guest.rdp) {
                        const link = document.createElement("a");
                        link.href = "https://vm.lajas.tech/rdp/" + encodeURIComponent(guest.name);
                        link.target = "_blank";
                        link.rel = "noreferrer";
                        link.textContent = "Open desktop (RDP)";
                        row.append(" · ", link);
                    }
                    if (guest.ssh) {
                        const command = document.createElement("code");
                        command.textContent = guest.ssh;
                        row.append(" · Native SSH: ", command);
                    }
                    this.append(row);
                }
            } catch {
                this.textContent = "KubeVirt discovery unavailable. Reload to retry.";
            }
        }
    });
}
