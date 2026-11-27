# Pipeline reports portal

The portal provides a landing page for rendered Quarto pipeline reports in
the Box `MEG/Data` workspace. It discovers datasets that have
`derivatives/pipeline_report/_output/report.html` and serves that HTML together
with its local assets. It does not expose the rest of the dataset tree.

## Local preview

From the `nw-main` checkout, install the optional server dependency and run the
portal bound to localhost:

```powershell
python -m pip install -r requirements-reports-portal.txt
python scripts/reports_portal.py --data-root "C:\Users\hz3752\Box\MEG\Data"
```

Open `http://127.0.0.1:8765/` on the host computer. The page refreshes its
dataset list on each visit, so newly rendered reports appear without rebuilding
the portal.

## Network deployment requirements

The app defaults to `127.0.0.1`. Keep that binding for local preview. Do not
bind it to a LAN or wildcard address until the company VPN route and firewall
scope have been confirmed. The app has no user login; network access must be
restricted to the company VPN, and HTTPS should terminate at an approved
reverse proxy or web server.

Before colleagues can use it, the host needs a stable address reachable from
their VPN clients, an inbound firewall rule limited to the VPN client subnet,
and an internal DNS record for a hostname such as
`reports.neurowaves.science`. The host computer must remain awake and Box must
keep the report folders synced. The workstation's current active address is
DHCP-assigned, so it should not be used as a permanent DNS target until IT
provides a reservation or another stable address.

Because the portal serves rendered reports, anyone who can reach it can read
those reports. Keep the VPN/firewall boundary in place and share the hostname
only with the intended company audience.
