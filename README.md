# NetLab

Simulator jaringan berbasis web, mirip EVE-NG/PNETLab. Router (FRRouting) dan PC (Alpine)
berjalan sebagai container Docker. VM QEMU dari image `.qcow2` milikmu sendiri juga bisa dijalankan.
Setiap kabel atau switch adalah Linux bridge, sehingga link bisa ditambah atau dicabut saat lab berjalan.

## Login default

| | User | Password |
|---|---|---|
| Web NetLab | `admin` | `netlab` |
| Console / SSH appliance (.ova) | `root` | `netlab` |

Setelah login dengan password default, NetLab langsung meminta password baru (minimal 8 karakter). Login
root di appliance juga wajib ganti password saat pertama kali. Segera ganti keduanya, terutama kalau server
bisa diakses dari jaringan lain atau internet. Akun `admin` / `netlab` hanya dibuat saat instalasi baru;
server yang sudah punya user tidak berubah.

## Instalasi di server (Ubuntu / Debian)

Repo ini private, jadi installer butuh token GitHub yang punya akses baca ke `Saypul/netlab`.
Buat fine-grained token di GitHub → Settings → Developer settings, dengan izin *Contents: Read-only* untuk repo ini.

    TOKEN=github_pat_xxx
    curl -fsSL -H "Authorization: token $TOKEN" \
      https://raw.githubusercontent.com/Saypul/netlab/main/install.sh | sudo NETLAB_GITHUB_TOKEN=$TOKEN bash

Installer melakukan hal berikut:
- memasang Docker, QEMU, dnsmasq, dan Python;
- mengambil rilis terbaru ke `/opt/netlab`;
- membuat service `netlab` dan perintah `netlab`;
- menampilkan alamat web untuk login.

Variabel yang bisa diatur: `NETLAB_DIR`, `NETLAB_PORT` (default 8765), dan `NETLAB_REF` (tag/branch tertentu).

Perintah di server:

    netlab version | status | restart | logs
    netlab update --check     # cek rilis baru di GitHub
    netlab update             # update (minta konfirmasi; -y untuk langsung)
    netlab token              # ganti token GitHub
    netlab user list | passwd <user> | deluser <user>

Menjalankan manual tanpa installer: `sudo ./run.sh`, lalu buka `http://<server>:8765/`.

Variabel env: `NETLAB_HOST` (default 0.0.0.0), `NETLAB_PORT` (8765), `NETLAB_JWT_TTL` (detik, default 43200), `NETLAB_DATA`.

## Update online

- NetLab mengecek rilis baru di GitHub setiap 6 jam. Kalau ada, tombol **Update to x.y.z** muncul di kanan atas
  beserta catatan rilis dan daftar perubahannya. Dari CLI: `netlab update`.
- Proses update: ambil rilis baru, pasang dependency Python, restart service, lalu tunggu NetLab menyala.
  Kalau versi baru gagal menyala dalam 60 detik, NetLab otomatis kembali ke versi sebelumnya.
- Lab yang sedang jalan tetap jalan. Folder `data/` (lab, image VM, user, login AI, token) tidak disentuh.
- Update ditolak kalau ada perubahan kode lokal yang belum di-commit di folder instalasi.
- Status dan log update ada di `data/update.json` dan `data/update.log`.

Membuat rilis (dari mesin developer):

    ./release.sh 1.1.0 "Console VM dibagi dengan asisten AI"

Skrip ini menulis `VERSION`, commit, membuat tag `v1.1.0` (pesannya jadi catatan rilis), lalu push setelah
dikonfirmasi. Semua server NetLab kemudian melihat update tersebut.

Klik nomor versi di samping logo NetLab untuk mengecek update kapan saja. Kalau server belum punya token
GitHub, kolom token muncul di situ (sama dengan `netlab token`).

## Appliance VMware (.ova), seperti EVE-NG

Untuk Windows dan Mac Intel: satu file `NetLab-x.y.z.ova` yang tinggal di-import ke VMware Workstation
(Pro, sekarang gratis), Player, atau Fusion.

1. VMware: **File > Open**, pilih file `.ova`, beri nama, **Import**.
2. Sebelum dinyalakan: **Edit virtual machine settings > Processors**, centang
   **Virtualize Intel VT-x/EPT or AMD-V/RVI** (supaya VM router di dalam NetLab cepat). Atur RAM/CPU sesuai
   kebutuhan (default 8 GB, 4 CPU). Jaringan default NAT; pilih Bridged kalau mau diakses dari PC lain.
3. Nyalakan. Layar console menampilkan alamat yang dibuka di browser. Login web: `admin` / `netlab`.
4. Login console/SSH: `root`, password pertama `netlab` (wajib diganti saat login pertama).

Catatan Windows: kalau Hyper-V, WSL2, atau Docker Desktop aktif, VMware tidak bisa memberi VT-x ke VM, jadi
VM router berjalan lambat. Router/PC container (FRR, Alpine) tidak terpengaruh.

Setiap salinan yang di-import membuat SSH host key dan machine id sendiri saat boot pertama.
Appliance tidak berisi token GitHub: untuk update online, klik nomor versi di web lalu tempel token
(atau `netlab token` di console).

Membuat file `.ova` (di server Linux dengan KVM, sekitar 20 menit, perlu ~10 GB disk kosong):

    appliance/build-ova.sh v1.0.1      # hasil: dist/NetLab-1.0.1.ova

## Cara pakai

- **Device**: seret device (dikelompokkan per Router, Switch, Firewall, PC/Host) ke lembar lab.
  Bisa juga klik device lalu klik lembar lab; tahan Shift untuk menaruh beberapa sekaligus.
- **Connect (L)**: klik dua node, atau node lalu switch. Interface kosong berikutnya dipakai otomatis.
- Double-click node yang sedang berjalan untuk membuka konsol (vtysh/bash/sh) di browser.
- Konfigurasi router tersimpan saat kamu menjalankan `write memory` di vtysh.
  **Wipe** mengembalikan node ke konfigurasi awalnya.
- **Demo lab**: R1–R3 menjalankan OSPF, PC1 (192.168.1.10) dan PC2 (192.168.3.10).

## Image QEMU (Cisco vIOS, MikroTik CHR, VyOS, dll.)

    apt install qemu-system-x86 qemu-utils

**Download dari ishare2:** klik **Download / upload VM image** di atas daftar Device, atau klik perangkat abu-abu
("no image"). Bagian **Download from ishare2** menampilkan image dari daftar
[ishare2](https://github.com/pnetlabrepo/ishare2) (sekarang dilanjutkan di `ishare2-org/ishare2-cli`) untuk perangkat
yang dipilih; kolom pencarian mencari di semua ~460 image QEMU ishare2. Klik **Download**, maka server sendiri
yang mengunduh dari labhub.eu.org (cadangan: drive.labhub.eu.org), jadi browser boleh ditutup.
- Progres tampil di panel Device dan bisa dibatalkan. Hanya satu download yang berjalan dalam satu waktu.
- Ukuran dan MD5 setiap file dicek. Archive `.tgz`/`.tar`/`.zip` dibongkar, hanya disk `.qcow2` dan `.iso` yang diambil;
  file lain (template `.yml`, skrip, catatan) diabaikan dan tidak pernah dijalankan. Disk raw yang bernama `.qcow2`
  (umum di image EVE-NG) otomatis dikonversi ke qcow2.
- Image disimpan dengan nama foldernya di ishare2 (huruf kecil), misalnya `vios-15.5.3m` atau `huaweiar1k-5.170`.
  Nama itu mengikuti template EVE-NG/PNETLab, jadi setelan katalog langsung terpakai. Untuk ~55 image tanpa
  template, grupnya ditebak dari nama. Image seperti ini terlihat dengan memilih **Other (custom image)** di dialog.
- Daftar image (`labhub.json` dari rilis `ishare2-org/mirrors`) disimpan di `data/ishare2-index.json` dan
  diperbarui sehari sekali. Sumber lain bisa diatur dengan `NETLAB_ISHARE2_RELEASE`.
- Image di ishare2 adalah unggahan komunitas; pastikan kamu berhak memakai image vendor yang diunduh.

**Upload dari browser:** tetap ada di dialog yang sama, bagian **Upload your own file**. Bisa juga dengan mengklik perangkat
abu-abu ("no image"), maka jenis perangkatnya langsung terpilih.
- Pilih jenis perangkat, isi versinya, lalu pilih file disk. Image disimpan di `data/images/qemu/<kunci>-<versi>/`.
- Untuk image di luar katalog, pilih **Other (custom image)** lalu isi nama, grup, RAM, jumlah interface,
  network card, dan disk bus.
- Jenis perangkat dan versi diisi otomatis dari nama file, misalnya `vyos-1.4.0-generic-amd64.iso` menjadi
  VyOS 1.4.0. Cek dulu sebelum upload.
- Format yang diterima: `.qcow2`, `.img`, `.raw`, `.vmdk` (satu file), `.vhd`, `.vhdx`, `.vdi`, dan `.iso`.
  Selain qcow2 dan iso, file otomatis dikonversi ke qcow2. File `.zip` harus di-unzip dulu.
- `.iso` (misalnya VyOS) disimpan sebagai `cdrom.iso` (read-only), ditambah disk kosong `disk.qcow2`
  (default 8 GB, bisa diatur saat upload). VM boot dari disk dulu, dan kalau disk masih kosong, boot dari CD.
  Jalankan installernya (VyOS: `install image`), maka boot berikutnya dari disk. **Wipe** mengosongkan disk node lagi.
- Disk yang merujuk ke file lain (backing file atau external data file) ditolak.
- Upload ditolak kalau sisa disk server kurang dari 2 GB (`NETLAB_DISK_RESERVE_MB`).
- Hanya satu upload yang bisa berjalan dalam satu waktu.
- Di dialog yang sama ada daftar image beserta tombol Delete. Image yang masih dipakai node di sebuah lab
  tidak bisa dihapus.

Cara manual dari server:

    mkdir -p data/images/qemu/vyos && cp vyos.qcow2 data/images/qemu/vyos/

Opsional `data/images/qemu/<nama>/netlab.json`:

    {"label": "VyOS 1.4", "category": "router", "nic": "virtio-net-pci", "disk_if": "virtio",
     "extra": [], "iface_prefix": "eth", "iface_start": 0}

`category` menentukan grup image di daftar **Device**: `router`, `switch`, `firewall`, atau `host`.
Tanpa category, image masuk grup Other. Image Cisco memakai `"nic": "e1000"`. Setiap node mendapat
overlay copy-on-write, jadi image dasarnya tidak ikut berubah. Konsolnya memakai serial
(telnet ke 127.0.0.1, dijembatani ke browser). Satu koneksi per VM dibagi ke semua tab yang membukanya, dan tab baru
langsung menampilkan output terakhir.

Contoh MikroTik CHR (sudah terpasang di `data/images/qemu/mikrotik-chr-7.25/`):

    {"label": "MikroTik CHR 7.25", "category": "router", "nic": "e1000", "disk_if": "ide",
     "iface_prefix": "ether", "iface_start": 1}

### Katalog perangkat

Katalog mengikuti ishare2: isinya ~140 perangkat yang image-nya tersedia di ishare2 (Cisco, Juniper, Huawei,
Fortinet, Palo Alto, Check Point, H3C, Arista, Nokia, F5, VMware, dan lainnya). Setelannya (RAM, CPU, jumlah
dan nama interface, network card, opsi QEMU) diambil dari template EVE-NG/PNETLab yang dipakai ishare2.
Daftar **Device** mengelompokkannya per Router, Switch, Firewall, PC/Host, dan Other. Perangkat yang belum punya
image tampil abu-abu; klik untuk download dari ishare2 atau upload sendiri.

- Kunci folder sama dengan nama template EVE-NG: `vios`, `viosl2`, `csr1000vng`, `xrv9k`, `nxosv9k`, `veos`,
  `vmxvcp`/`vmxvfp`, `vqfxre`/`vqfxpfe`, `vjunosrouter`, `vjunosswitch`, `huaweiar1k`, `ne40e`, `ce12800`,
  `huaweiusg6kv`, `fortinet`, `paloalto`, `cpsg`, `win`, `linux`, dan seterusnya (lihat `qemu_catalog.json`).
  Taruh `.qcow2` di `data/images/qemu/<kunci>-<versi>/`, misalnya `data/images/qemu/vios-15.9.3/`.
- Nama lama tetap dikenali: `fortigate` → `fortinet`, `windows` → `win`, `c8000v`/`cat8000v` → `catalyst8000v`,
  `iosv` → `vios`, `iosvl2` → `viosl2`.
- Seperti EVE-NG, bus disk ditentukan dari nama file: `hda.qcow2` IDE, `virtioa.qcow2` virtio, `scsia.qcow2` SCSI;
  nama lain memakai `disk_if` dari katalog.
- Network card juga mengikuti EVE-NG: template yang tidak menyebut `qemu_nic` memakai e1000 (NX-OSv 9K, vEOS,
  CSR1000v, ASAv, vSRX, Palo Alto, Windows, dan lainnya). Kartu virtio dijalankan dengan `ctrl_vlan=off`, jadi
  QEMU tidak membuang frame VLAN yang tidak didaftarkan guest. Trunk 802.1Q meneruskan semua VLAN seperti kabel.
- Network card bisa diganti dari web: per image di **Download / upload VM image → Images on the server**
  (berlaku untuk semua node image itu, disimpan di `netlab.json`; "Catalog" kembali ke setelan katalog), atau per node
  di **Settings → Network card** ("Image" mengikuti image). Pilihan: virtio, e1000, e1000e, vmxnet3, rtl8139,
  e1000-82545em, i82559er, i82557b, pcnet. Berlaku saat node dijalankan berikutnya; node harus berhenti dulu.
- Node baru diberi nama sesuai perangkatnya: `CE12800-1`, `vIOS-L2-1`, `NE40E-1`, `NXOSv9K-1`, `MikroTik-1`,
  `vMX-VCP-1` + `vMX-VFP-1`, `FRR-1`, `PC-1`. Image upload di luar katalog memakai labelnya tanpa nama vendor
  (label "Huawei NE40" → `NE40-1`). Nama tetap bisa diganti lewat menu **Rename**.
- Nama port mengikuti nama di VM, sama seperti EVE-NG: vIOS-L2 `Gi0/0`–`Gi0/3` lalu `Gi1/0`, NX-OSv 9K `mgmt0` lalu
  `Ethernet1/1`, vEOS `Management1` lalu `Ethernet1`, CSR1000v `GigabitEthernet1`, XRv9k `MgmtEth0/RP0/CPU0/0` +
  2 port `unused` lalu `GigabitEthernet0/0/0/0`, vSRX 3.0 `fxp0` lalu `ge-0/0/0`. Label di kabel memakai singkatan
  yang juga dipakai perangkatnya (`Gi1/1`, `Eth1/1`).
- Huawei NE40E/NE5000E/NE9000/CX: port pertama `GE0/0/0` (management), port kedua `unused` (tidak terhubung
  ke interface mana pun), port data `Ethernet1/0/0` mulai dari port ketiga. CE6800/CE12800: `MEth0/0/0`, `unused`,
  lalu `GE1/0/x`. Image NE40E yang diuji hanya meneruskan trafik tanpa tag; trunk 802.1Q, Vlanif, dan
  sub-interface dot1q tidak menjawab meskipun frame bertag sampai ke VM.
- vMX dan vQFX terdiri dari dua VM: VCP (control plane) + VFP (forwarding), RE + PFE. Saat VCP atau RE ditaruh
  di lab, NetLab otomatis menambah VFP/PFE dari image dengan versi paling mirip dan menyambungkan port internalnya
  (vMX: VCP `em1` ↔ VFP `int`; vQFX: RE `em1` ↔ PFE `em1`). Kalau di lab sudah ada VFP/PFE yang belum tersambung,
  itu yang dipakai. Untuk node yang sudah ada, pakai menu **Connect VFP** / **Connect PFE**. Image VFP/PFE harus
  sudah diunduh. Konfigurasi lewat console VCP/RE; port data ada di VFP (`ge-0/0/x`) dan RE (`xe-0/0/x`).
  vJunos-router dan vJunos-switch cukup satu VM.
- Ikon mengikuti jenis perangkat (router, switch, firewall, load balancer, wireless controller, hypervisor,
  controller/management, PC, server), dengan strip warna vendor (Cisco, Juniper, Huawei, Fortinet, dan lainnya).
- Perangkat bertanda **VNC** memakai console grafis di EVE-NG. NetLab baru punya console serial, jadi console-nya
  bisa kosong.
- Setelan katalog adalah default dari template dan belum diuji per vendor; yang sudah dicoba boot di NetLab:
  MikroTik CHR dan Cisco vIOS. Semuanya bisa ditimpa lewat `netlab.json` di folder image.
- Sebelum start, VM dicek dulu: kalau RAM-nya melebihi RAM bebas server dikurangi cadangan 256 MB
  (`NETLAB_RAM_RESERVE_MB`), node ditolak start.

Membangun ulang katalog (mesin developer, perlu PyYAML dan internet): `python3 build_catalog.py`.

## Cloud (koneksi ke jaringan luar)

Grup **Cloud** di daftar Device:

- **NAT Cloud (internet):** langsung bisa dipakai. Semua lab berbagi satu bridge `nlnat0` dengan gateway
  10.250.250.1/24 dan DHCP 10.250.250.128–254 (dnsmasq). Trafik keluar memakai alamat server, jadi node bisa
  menjangkau LAN server dan internet, sedangkan LAN tidak bisa menjangkau node.
  Node tidak bisa mengakses jaringan Docker maupun port Docker yang di-publish di server.
  Subnet bisa diubah dengan `NETLAB_NAT_SUBNET`.
- **Cloud pnet0 (server LAN):** bridge L2 langsung ke LAN server, seperti pnet0 di EVE-NG. Node tercolok ke LAN,
  bisa memakai IP dari LAN itu atau DHCP-nya, dan bisa diakses dari LAN.
  Fitur ini butuh bridge `pnet0` di server (lihat di bawah). Selama belum ada, entrinya tampil abu-abu.

### Membuat pnet0 (mengubah jaringan server, lakukan dengan hati-hati)

Kalau server hanya punya satu NIC, membuat `pnet0` berarti memindahkan IP server dari NIC itu ke bridge
`pnet0`. Kalau gagal, server tidak bisa diakses lewat jaringan. Kalau ada NIC cadangan tanpa IP, lebih aman
memakai NIC itu sebagai anggota `pnet0`.

Sebelum mulai:
1. Pastikan kamu punya akses console di luar jaringan (console hypervisor, IPMI, atau monitor langsung).
   Itulah jalan kembali kalau SSH terputus.
2. Kalau server adalah VM, izinkan MAC lain lewat NIC-nya. Di Proxmox: VM → Firewall → Options → MAC filter = No.
   Di VMware: aktifkan MAC address changes dan forged transmits. Kalau tidak, frame dari MAC node lab dibuang.
3. Pilih waktu sepi. Jaringan server terputus beberapa detik saat netplan diterapkan.

Langkah:

    cp host-network/01-netcfg-pnet0.example.yaml host-network/01-netcfg-pnet0.yaml
    nano host-network/01-netcfg-pnet0.yaml       # isi NIC, MAC, IP, gateway, DNS server ini
    cp /etc/netplan/01-netcfg.yaml host-network/01-netcfg.yaml.orig
    cp host-network/01-netcfg-pnet0.yaml /etc/netplan/01-netcfg.yaml
    netplan try --timeout 120      # tekan Enter kalau SSH masih jalan; kalau tidak, otomatis dikembalikan
    systemctl restart netlab       # Cloud pnet0 lalu muncul di grup Cloud

Netplan bisa memperingatkan bahwa perubahan bridge tidak selalu bisa dikembalikan otomatis.
Kalau server tidak bisa diakses, buka console lalu jalankan (dari folder NetLab):

    cp host-network/01-netcfg.yaml.orig /etc/netplan/01-netcfg.yaml
    netplan apply && ip link del pnet0

## AI assistant (Claude Code, Codex, OpenCode, 9Router)

Tombol **AI assistant** di kanan atas membuka panel AI di sisi kanan, menggantikan panel Lab selama terbuka.
Pilih asistennya, lalu klik **Start on <lab>**. Asisten bekerja pada lab yang sedang dibuka, sedangkan console router
tetap di bawah. Lebar panel bisa diubah dengan menyeret tepi kirinya.
- **Claude Code**: login dengan akun Claude (Pro/Max) atau API key Anthropic.
- **Codex**: login dengan akun ChatGPT (Plus/Pro) lewat kode perangkat. Buka `https://auth.openai.com/codex/device`
  lalu masukkan kodenya. Kalau ditolak, aktifkan dulu *device code authorization* untuk Codex di pengaturan
  keamanan ChatGPT.
- **OpenCode** (open source): bisa langsung dipakai dengan model gratis. Ketik `/connect` atau klik **Sign in**
  untuk memakai Claude, ChatGPT, GitHub Copilot, dan provider lain.
- **9Router (Claude Code)**: Claude Code lewat proxy [9Router](https://github.com/decolua/9router), jadi bisa
  memakai provider/combo apa pun yang terhubung di dashboard 9Router. Klik **Connect**, isi URL 9Router
  (default `http://127.0.0.1:20128`, bisa diganti dengan `NETLAB_9ROUTER_URL`), API key dari dashboard 9Router,
  dan nama model atau combo (mis. `cc/claude-sonnet-4-5`). NetLab mengecek key-nya saat Connect.

Login disimpan per user NetLab di `data/ai/users/<user>/<provider>` (9Router: `data/ai/users/<user>/9router.json`),
terpisah dari login Claude/Codex lain yang ada di server. Setiap user login dengan akunnya sendiri dan tidak
melihat akun atau riwayat sesi user lain. Login lama di `data/ai/home/<provider>` otomatis dipindah ke user `admin`. Asisten mengakses lab lewat `nlctl`, yang bisa:
- membaca topologi (`nlctl lab`);
- menjalankan perintah di node (`nlctl run R1 "show ip route"`): vtysh/shell untuk container, serial console untuk VM;
- menjalankan atau mematikan node.

Sebelum menjalankan perintah, asisten meminta izin, kecuali kamu mengizinkannya. `nlctl` mengakses lab lewat API server
NetLab di 127.0.0.1. Karena itu Codex tetap berjalan di sandbox-nya sendiri dan hanya diberi akses jaringan,
supaya bisa menghubungi server NetLab.

Console VM dibagi: tab console kamu dan asisten memakai console yang sama sekaligus, dan yang diketik asisten
terlihat di tab kamu. Saat asisten mengakses sebuah node, console node itu otomatis terbuka di bawah dengan
label "AI working", dan node-nya diberi garis oranye di lembar lab. Untuk router FRR/PC, tab "AI commands"
menampilkan perintah dan output-nya. Asisten mengakses node satu per satu: perintah berikutnya menunggu sampai
perintah sebelumnya selesai. Setiap asisten butuh RAM bebas sekitar 400 MB (`NETLAB_AI_MIN_RAM_MB`). Asisten berjalan sebagai root di server,
sama seperti NetLab sendiri.

### Menjalankan 9Router di server

    npm install -g 9router @anthropic-ai/claude-code
    sudo NETLAB_DIR=/root/netlab NETLAB_9ROUTER=1 ./install.sh    # atau jalankan `9router` sendiri

`NETLAB_9ROUTER=1` memasang service `9router` (port 20128, data di `/var/lib/9router`, password dashboard
pertama di `data/9router_initial_password`). Buka `http://<server>:20128/dashboard`, ganti password-nya,
hubungkan provider, lalu buat API key untuk tiap user NetLab.

## Login dan user

Login memakai username/password (default `admin` / `netlab`, lihat [Login default](#login-default)), lalu server
menerbitkan JWT (HS256) yang berlaku 12 jam.
- Password di-hash dengan PBKDF2-SHA256 dan disimpan di `data/users.json`. Kunci JWT ada di `data/jwt_secret`.
- Ganti password lewat tombol **Change password** di UI. Semua sesi lama user itu otomatis keluar.
- 5 kali gagal login dari IP yang sama memicu jeda 5 menit.

### Multi user: lab terpisah per user

Setiap lab punya pemilik (user yang membuatnya). Daftar lab hanya menampilkan lab milik user itu sendiri, dan
semua API serta console lab lain ditolak ("lab not found"), termasuk lewat `nlctl` asisten AI. Jadi dua user yang
membuat lab bersamaan tidak saling melihat atau mengubah lab, node, console, dan sesi AI masing-masing.
User `admin` melihat semua lab (nama pemiliknya ditampilkan di daftar lab); lab lama tanpa pemilik menjadi
milik `admin`. Update server hanya bisa dilakukan `admin`, karena me-restart server untuk semua user.
Image QEMU tetap dipakai bersama, dan image yang masih dipakai lab mana pun tidak bisa dihapus.

Kelola user dari server:

    cd /root/netlab
    .venv/bin/python auth.py list
    .venv/bin/python auth.py passwd <user>    # buat user baru / reset password (lupa password)
    .venv/bin/python auth.py deluser <user>

Untuk mengeluarkan semua sesi sekaligus: hapus `data/jwt_secret` lalu `systemctl restart netlab`.

## Keamanan

Server berjalan sebagai root dan mengendalikan Docker. Setiap user yang bisa login punya akses
setara root ke server ini, jadi berikan akun hanya kepada orang yang dipercaya.
Lalu lintas masih HTTP biasa: password dan JWT bisa disadap di jaringan. Untuk akses lewat internet,
pasang HTTPS (reverse proxy nginx/Caddy) atau set `NETLAB_HOST=127.0.0.1` dan akses lewat SSH tunnel.
