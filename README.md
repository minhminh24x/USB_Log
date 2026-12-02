# 🔌 USB Monitor & Activity Logger (Universal Portable)

<p align="center">
  <img src="https://img.shields.io/badge/Version-2.0.0-blue.svg" alt="Version 2.0.0" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6.svg?logo=windows" alt="Platform" />
  <img src="https://img.shields.io/badge/CPU%20Usage-0.0%25%20(Zero--Polling)-success.svg" alt="Zero Polling" />
  <img src="https://img.shields.io/badge/VeraCrypt-Supported-9cf.svg" alt="VeraCrypt Supported" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License MIT" />
</p>

Một giải pháp **giám sát, kiểm toán và đếm số lần cắm/rút USB di động (Portable USB Audit & Activity Logger)**, hoạt động hoàn toàn độc lập trên mọi thiết bị Windows mà **không cần cài đặt Python** hay bất kỳ phần mềm bên thứ ba nào.

Ứng dụng được thiết kế theo tiêu chuẩn **Passive Read Listener**: Tuyệt đối không can thiệp, không mã hóa và không làm thay đổi bất kỳ dữ liệu có sẵn nào trên USB của bạn.

---

## ✨ Tính Năng Nổi Bật

- ⚡ **Kiến Trúc Win32 Event-Driven 100% (Zero-Polling):** Sử dụng trực tiếp `kernel32.ReadDirectoryChangesW` từ Windows Kernel (tự phục hồi khi buffer overflow `ERROR_NOTIFY_ENUM_DIR`). Tiêu hao **0.0% CPU** khi rảnh.
- ⏏️ **Hỗ Trợ Rút USB An Toàn (Safe Eject & Windows Shutdown):** Lắng nghe `WM_DEVICECHANGE` (`DBT_DEVICEQUERYREMOVE`) và `WM_QUERYENDSESSION`, tự động nhả handle và chốt phiên tức thì khi bạn bấm *Safely Remove Hardware* — không bao giờ gặp lỗi *"device is currently in use"*.
- 📊 **Dashboard Kiểm Toán HTML5 Offline (`dashboard.html`):** Giao diện phân tích trực quan 100% offline mở 1-click bằng `open_dashboard.bat` (KPI, tìm kiếm & lọc sự kiện, lịch sử phiên theo tên máy/user, biểu đồ, cây thư mục).
- 🔐 **Giám Sát Vùng Mã Hóa VeraCrypt Chính Xác (`QueryDosDeviceW`):** Nhận diện chuẩn ổ đĩa ảo `\Device\VeraCryptVolume*`, ghi log Mount/Unmount, hỗ trợ đầy đủ Smart Move Pairing và đường dẫn tương đối bên trong ổ mã hóa.
- 🔢 **Bộ Đếm Phiên, Metadata Máy Chủ & Lưu Trữ Nguyên Tử (Atomic Storage):** Đếm số lần cắm, ghi nhận tên máy/user/OS, thống kê dung lượng `In/Out`, bảo vệ `state.json` bằng ghi nguyên tử kèm bản sao lưu `.bak` chống hỏng file khi rút đột ngột.
- 🌳 **Cây Thư Mục Trực Quan (`root.txt`):** Sơ đồ cây chỉ gồm Folder kèm dấu `/`, chống vòng lặp symlink, tự động làm mới khi tạo, đổi tên **và cả khi xóa thư mục**.
- 📋 **Clipboard Out Không Xung Đột (`GetClipboardSequenceNumber`):** Không khóa Clipboard định kỳ, hỗ trợ phân biệt `Cut` nội bộ (`Move`) với `Cut`/`Copy` ra máy tính (`Out`), tùy chọn băm **SHA-256** (`forensic_sha256_on_out`).
- ⚙️ **Cấu Hình Linh Hoạt (`config.json`) & Cảnh Báo Tùy Chọn:** Tùy chỉnh ngưỡng gom nhóm, xoay vòng log (`max_log_size_mb`), bộ lọc mở rộng, và cảnh báo bất đồng bộ qua Telegram/Discord Webhook.
- 🚀 **Cài Đặt, Gỡ Cài Đặt 1-Click & CLI Chuyên Nghiệp:** Hỗ trợ `--status`, `--stop` (dừng êm), `--report`, `--open-dashboard`, `--target`.

---

## 📁 Cấu Trúc Thư Mục Dự Án

```text
usb_log/
├── .gitignore                   # Loại trừ file rác, cache, giữ file chạy phân phối
├── README.md                    # Tài liệu giới thiệu tổng quan & hướng dẫn
├── LICENSE                      # Giấy phép mã nguồn mở MIT
├── CHANGELOG.md                 # Lịch sử cập nhật phiên bản chi tiết
├── VERSION                      # Phiên bản hiện tại (2.0.0)
├── requirements.txt             # Thư viện build (pyinstaller)
├── build.bat                    # Script 1-click biên dịch USB_Monitor.exe & đồng bộ USB_Log/
├── usb_monitor.py               # Entry point & giao diện dòng lệnh (CLI)
│
├── src/                         # Kiến trúc Engine module hóa v2.0
│   ├── __init__.py
│   ├── win32_api.py             # Wrapper Win32 64-bit, Safe Eject Window, Clipboard, Mutex
│   ├── engine.py                # USBMonitorEngine cốt lõi (Watcher, Debounce, Move Pairing)
│   ├── storage.py               # AtomicStateStore (.bak), MultiFormatLogger (TXT/MD/JSONL)
│   ├── tree.py                  # Trình tạo cây thư mục an toàn (chống symlink loop)
│   ├── dashboard.py             # Trình tạo Dashboard HTML5 Offline tự chứa
│   ├── config.py                # Tải & kiểm tra cấu hình config.json
│   └── alerts.py                # Cảnh báo bất đồng bộ Telegram/Discord (tùy chọn)
│
├── scripts/                     # Mã nguồn kịch bản triển khai (Single Source of Truth)
│   ├── open_dashboard.bat       # [1-Click] Mở Dashboard kiểm toán HTML5 Offline
│   ├── setup_autorun.bat        # [1-Click] Cài tự động chạy khi cắm USB vào máy
│   ├── setup_autorun_pc.ps1     # Script PowerShell đăng ký Task Scheduler (có retry)
│   ├── uninstall_autorun.bat    # [1-Click] Gỡ cài đặt tự động chạy khỏi máy tính
│   ├── uninstall_autorun_pc.ps1 # Script PowerShell dừng êm (--stop) & gỡ Task Scheduler
│   └── create_stealth_usb.ps1   # Công cụ thiết lập chế độ ngụy trang (portable)
│
├── tests/                       # Bộ kiểm thử tự động Unit & Integration (unittest)
│   └── test_usb_monitor.py
│
├── docs/                        # Tài liệu thiết kế & kỹ thuật
│   ├── ARCHITECTURE.md          # Chi tiết kỹ thuật Win32 Event-Driven, Safe Eject & VeraCrypt
│   ├── DESIGN.md                # Tài liệu thiết kế tổng hợp ban đầu
│   └── ROADMAP.md               # Tầm nhìn mở rộng dự án
│
└── USB_Log/                     # THƯ MỤC PHÂN PHỐI PORTABLE (Copy trực tiếp vào USB)
    ├── USB_Monitor.exe          # Bản chạy độc lập (chạy ngầm, không cần Python)
    ├── open_dashboard.bat       # [1-Click] Mở Dashboard kiểm toán HTML5 Offline
    ├── setup_autorun.bat        # [1-Click] Cài tự động chạy khi cắm USB
    ├── uninstall_autorun.bat    # [1-Click] Gỡ cài đặt tự động chạy
    ├── HUONG_DAN_SU_DUNG.md     # Hướng dẫn sử dụng chi tiết (Markdown)
    ├── HUONG_DAN_SU_DUNG.txt    # Hướng dẫn nhanh cho người dùng cuối
    └── scripts/                 # PowerShell backend (tự đồng bộ từ scripts/ khi build)
        ├── setup_autorun_pc.ps1
        ├── uninstall_autorun_pc.ps1
        └── create_stealth_usb.ps1
```

---

## 🚀 Hướng Dẫn Sử Dụng Nhanh

### Bước 1: Sao chép vào USB
Tải hoặc copy toàn bộ thư mục **`USB_Log/`** vào thư mục gốc trên USB của bạn (ví dụ: `E:\USB_Log`).

### Bước 2: Chọn 1 trong 3 cách vận hành

#### CÁCH 1: Khởi chạy tức thì bằng chuột (Quick Run)
* Mở thư mục `E:\USB_Log`.
* Nhấp đúp chuột vào file **`USB_Monitor.exe`**.
* Ứng dụng sẽ tự động ẩn xuống chạy ngầm trong Windows, ghi nhận phiên cắm và bắt đầu ghi log.

#### CÁCH 2: Khởi chạy bằng lệnh hoặc script (Command Line)
* **Bằng PowerShell:**
  ```powershell
  Start-Process "E:\USB_Log\USB_Monitor.exe" -WindowStyle Hidden
  ```
* **Bằng CMD:**
  ```cmd
  start "" /B "E:\USB_Log\USB_Monitor.exe"
  ```

#### CÁCH 3: Cài đặt tự động chạy 100% khi cắm USB vào máy (Permanent Auto-Run)
* Dành cho máy tính cá nhân: **Cứ cắm chiếc USB này vào là máy tính tự động bật ngầm ứng dụng**, không cần phải mở thủ công.
* **Thao tác:** Mở `E:\USB_Log`, nhấp đúp vào **`setup_autorun.bat`** *(chọn Yes khi UAC hỏi quyền Admin)*.
* **Hoàn tất!** Script sẽ đăng ký tác vụ trong Windows Task Scheduler và tự kích hoạt luôn ứng dụng cho phiên hiện tại.

---

## 🗑️ Cách Gỡ Cài Đặt (Uninstall)

Khi bạn muốn hủy tính năng tự động chạy trên một máy tính nào đó:
1. **Cách 1 (Nhanh nhất):** Mở thư mục `USB_Log` trên USB, nhấp đúp vào **`uninstall_autorun.bat`**.
2. **Cách 2 (Thủ công):** Mở PowerShell với quyền Administrator và chạy lệnh:
   ```powershell
   schtasks /delete /tn AutoLaunch_USB_Logger /f
   ```

---

## 📊 Xem Lại Nhật Ký Trên USB

Toàn bộ kết quả được lưu trữ an toàn trong thư mục **`E:\USB_Log\USB_Logs\`**:

1. **Dashboard trực quan (Khuyên dùng):** Nhấp đúp **`E:\USB_Log\open_dashboard.bat`** (hoặc mở `E:\USB_Log\USB_Logs\dashboard.html`) để xem giao diện biểu đồ, lọc tìm sự kiện và lịch sử phiên 100% offline.
2. **Sơ đồ cây thư mục:** Mở file **`root.txt`** để xem phân cấp folder trên USB (kết thúc bằng dấu `/`).
3. **Nhật ký thao tác:**
   - `log_history.txt`: File nhật ký văn bản kèm dung lượng file.
   - `log_history.md`: File nhật ký định dạng Markdown chuẩn.
   - `log_history.jsonl`: File nhật ký cấu trúc JSON Lines (phù hợp phân tích dữ liệu).
4. **Bộ đếm phiên & cấu hình:**
   - `E:\USB_Log\.usb_data\state.json`: Chi tiết lịch sử từng lần cắm (kèm bản sao lưu `.bak`).
   - `E:\USB_Log\config.json`: Tùy chỉnh thông số vận hành (tự động tạo lần đầu).

*Ví dụ định dạng log:*
```text
================================================================================
SESSION #1 | PLUG-IN: 2026/10/12 01:34:09 | DRIVE: [E:] (KINGSTON (FAT32))
TỔNG SỐ LẦN CẮM ĐẾN NAY: 1 LẦN
================================================================================

2026/10/12 01:34:56 In Document/report.pdf
2026/10/12 01:34:58 Delete Trash/temp.tmp
2026/10/12 01:35:10 Out Media/video_demo.mp4
2026/10/12 01:36:00 In Music/ and 50 items (.mp3)
2026/10/12 01:37:05 [VeraCrypt] Đã MOUNT Container thành ổ đĩa [Z:] (SECURE_DATA)
2026/10/12 01:37:20 [VeraCrypt-Z:] In Private_Docs/contract.docx
2026/10/12 01:40:00 [VeraCrypt] Đã UNMOUNT Container khỏi ổ đĩa [Z:]
```

---

## 🛡️ Độ An Toàn Phần Cứng & Tuổi Thọ USB (Hardware Safety)

Nhiều người dùng lo ngại việc chạy phần mềm theo dõi trên USB có thể làm giảm tuổi thọ chip nhớ hoặc ảnh hưởng phân vùng. **USB Monitor được thiết kế bảo vệ phần cứng tối đa:**

1. **Hoàn toàn KHÔNG ảnh hưởng phân vùng (Partition-Safe):**
   - Ứng dụng hoạt động thuần túy ở tầng tệp tin thông thường (`File System`), tuyệt đối không can thiệp vào bảng phân vùng (Partition Table / MBR / GPT) hay gọi lệnh format/diskpart. Vùng dữ liệu và container VeraCrypt (`Private.hc`) được giữ nguyên 100%.
2. **Không làm hao mòn chip nhớ Flash (NAND Flash Wear & Wear Leveling):**
   - **Zero-Polling:** Khi không có ai thao tác file, ứng dụng "ngủ" hoàn toàn trên Windows Kernel (0% CPU, **0 byte đọc/ghi đĩa**), đèn USB không nháy, chip điều khiển mát rượi.
   - **Dung lượng ghi siêu nhỏ:** Nhờ bộ đệm Debounce 1.5s, toàn bộ dữ liệu ghi log trong cả ngày sử dụng bình thường **chưa tới 0.05 MB (50 KB)**. So với 1 bài hát MP3 (10 MB), lượng ghi này nhỏ hơn hàng trăm lần và không ảnh hưởng gì tới tuổi thọ 5 - 10 năm của chip nhớ.
3. **An toàn khi rút USB đột ngột (Sudden Unplug):**
   - File log chỉ mở ra để append đúng 1 dòng text và đóng lại ngay lập tức trong thời gian **< 0.001 giây (< 1ms)**. Suốt 99.99% thời gian cắm máy, file log luôn ở trạng thái đóng, không giữ handle dang dở, tránh nguy cơ lỗi hệ thống tệp.
4. **Nhận diện Di chuyển file (Smart Move Pairing):**
   - Trên phân vùng FAT32, thao tác Cut-Paste (`Ctrl + X` & `Ctrl + V`) vốn được hệ điều hành báo thành 2 sự kiện riêng biệt (`Delete` tại thư mục cũ và `In` tại thư mục mới). Hệ thống tự động ghép cặp thông minh theo tên file để ghi nhận chuẩn xác thành `Move FolderA/file to FolderB/`.

---

## 🛠️ Hướng Dẫn Dành Cho Lập Trình Viên (Build từ Source)

Nếu bạn muốn chỉnh sửa mã nguồn hoặc tự biên dịch lại file `.exe`:

1. **Yêu cầu:** Python 3.10 trở lên trên Windows.
2. **Cài đặt thư viện:**
   ```cmd
   pip install -r requirements.txt
   ```
3. **Biên dịch 1-Click bằng Batch script:**
   Chỉ cần nhấp đúp vào **`build.bat`** (hoặc chạy lệnh):
   ```cmd
   python -m PyInstaller --clean --onefile --noconsole --name USB_Monitor --distpath USB_Log usb_monitor.py
   ```
4. File nhị phân độc lập sẽ được xuất tự động vào: `USB_Log\USB_Monitor.exe`.

---

## 🗺️ Tầm Nhìn Phát Triển & Mở Rộng (Roadmap)

Dự án có lộ trình phát triển rõ ràng với các mục tiêu tiếp theo:
- **v2.0:** Mã hóa file log đầu cuối (AES-256-GCM), giao diện Web Dashboard / Tray GUI xem timeline trực quan.
- **v2.5:** Gửi cảnh báo tức thì qua Telegram Bot / Discord Webhook khi có hành vi bất thường.
- **v3.0:** Mở rộng đa nền tảng Linux (`inotify`) và macOS (`FSEvents`).

👉 Xem chi tiết tại [docs/ROADMAP.md](file:///d:/Code/01_Playground/usb_log/docs/ROADMAP.md).

---

## 📄 Bản Quyền & Giấy Phép (License)

Dự án được phân phối dưới giấy phép mã nguồn mở **MIT License**. Bạn được toàn quyền sử dụng, sửa đổi và phân phối lại cho mục đích cá nhân hoặc thương mại. Xem chi tiết tại tệp [LICENSE](file:///d:/Code/01_Playground/usb_log/LICENSE).
