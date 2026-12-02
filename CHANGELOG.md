# Changelog

Tất cả những thay đổi và cập nhật quan trọng của dự án **USB Monitor & Logger** sẽ được ghi lại trong tài liệu này.

Định dạng tuân theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.0.0/). Phiên bản áp dụng chuẩn [Semantic Versioning](https://semver.org/).

---

## [2.0.0] - 2026-12-02

### 🚀 Tính năng mới (Added)
- **Kiến trúc Module hóa (`src/`):** Tách mã nguồn lõi thành các phân hệ chuyên biệt (`win32_api.py`, `config.py`, `storage.py`, `tree.py`, `dashboard.py`, `alerts.py`, `engine.py`) giúp dễ bảo trì, mở rộng và kiểm thử tự động.
- **Hỗ trợ Rút USB An Toàn & Tắt Máy Windows (`WM_DEVICECHANGE` & `WM_QUERYENDSESSION`):** Tạo cửa sổ Win32 ẩn lắng nghe tín hiệu `DBT_DEVICEQUERYREMOVE` (Safely Remove Hardware) và tắt máy Windows. Ngay khi người dùng chọn Safe Eject, ứng dụng tức thì nhả handle thư mục, ghi chốt phiên (`SAFE EJECT`) và thoát sạch — triệt tiêu hoàn toàn lỗi *"This device is currently in use"*.
- **Dashboard Kiểm Toán HTML5 Offline (`USB_Logs/dashboard.html` & `open_dashboard.bat`):** Tự động xuất báo cáo HTML5 tương tác 100% offline (KPI tổng quan, bộ lọc theo hành động/phiên cắm, tìm kiếm tức thì, biểu đồ thống kê, sơ đồ cây thư mục, chống XSS).
- **Nhật ký cấu trúc JSONL (`log_history.jsonl`) & Xoay vòng log tự động (Log Rotation):** Bổ sung định dạng JSON Lines kèm giới hạn dung lượng file log (`max_log_size_mb`), ngăn tràn bộ nhớ USB.
- **Cấu hình linh hoạt (`config.json`):** Tự động sinh `USB_Log/config.json` cho phép tùy biến Debounce, Batch Threshold, Heartbeat, bộ lọc thư mục/đuôi file, SHA-256 checksum khi Copy ra (`forensic_sha256_on_out`), và cảnh báo bất đồng bộ qua Telegram / Discord Webhook.
- **Metadata Máy Chủ & Thống Kê Dung Lượng Phiên:** Ghi nhận `host_name`, `user_name`, `os_version`, dung lượng file (bytes), số lượng file `In/Out/Add/Move/Delete` trong từng phiên tại `state.json`.
- **Bộ lệnh CLI chuyên nghiệp & Dừng an toàn (`--stop`, `--status`, `--report`, `--open-dashboard`, `--target`):** Hỗ trợ gửi tín hiệu dừng sạch qua Named Win32 Event để `uninstall_autorun_pc.ps1` đóng phiên trọn vẹn trước khi gỡ cài đặt.
- **Bộ Kiểm Thử Tự Động (`tests/test_usb_monitor.py`):** 13 test cases unit + tích hợp trực tiếp Windows Kernel `ReadDirectoryChangesW`.

### 🛠️ Sửa lỗi & Tối ưu (Fixed & Optimized)
- **Khắc phục lỗi Race Condition & Hỏng `state.json`:** Dùng khóa đồng bộ riêng biệt + ghi nguyên tử (Atomic Write temp file + `os.replace`) kèm file dự phòng `state.json.bak` tự động khôi phục khi rút USB đột ngột.
- **Khắc phục lỗi Double `CloseHandle` & `INVALID_HANDLE_VALUE` 64-bit:** Quy định quyền sở hữu handle duy nhất cho luồng watcher (`CloseHandle` chỉ gọi 1 lần trong `finally`), chuẩn hóa `INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value` và `WinDLL(..., use_last_error=True)`.
- **Khắc phục xung đột Clipboard (`Zero-Contention`):** Dùng `user32.GetClipboardSequenceNumber()` để chỉ đọc Clipboard khi có thay đổi thực sự (không còn khóa Clipboard mỗi giây gây lỗi `Ctrl+C` trong Excel/IDE). Kết hợp đọc `Preferred DropEffect` để phân biệt `Cut` nội bộ (ghi `Move`) với `Cut` ra máy tính (ghi `Out`).
- **Khắc phục lỗi nhận diện VeraCrypt chính xác 100%:** Dùng `kernel32.QueryDosDeviceW` kiểm tra thiết bị `\Device\VeraCryptVolume...`, tránh nhận nhầm ISO/ổ mạng/USB thứ 2. Đồng thời sửa lỗi Smart Move Pairing, khử trùng lặp `Modify`, và đường dẫn tương đối cho sự kiện có tiền tố `[VeraCrypt-Z:]`.
- **Khắc phục lỗi không cập nhật `root.txt` khi xóa thư mục:** Duy trì tập `known_dirs` giúp nhận diện thư mục bị xóa/đổi tên, gắn đúng hậu tố `/` và làm mới `root.txt` tức thì.
- **Khắc phục lỗi lọc đường dẫn theo chuỗi con (Substring Bug):** Chuyển sang lọc theo từng thành phần đường dẫn (Path Component) để không bỏ sót file/thư mục có tên chứa `usb_log`.
- **Khắc phục lỗi định dạng `log_history.md` & tràn bộ đệm `ReadDirectoryChangesW`:** Sửa lỗi `text.startswith("=")` khiến tiêu đề Markdown bị bọc sai trong dấu backtick; tự động phục hồi khi gặp `ERROR_NOTIFY_ENUM_DIR` (1022).
- **Cải tiến Script Triển Khai:** Thêm vòng lặp retry 5 giây trong `setup_autorun_pc.ps1` (chờ Windows gán ký tự ổ), sửa lỗi đường dẫn cứng ký tự ổ đĩa và bảng mã PowerShell 5.1 trong `create_stealth_usb.ps1`, bỏ pause trùng lặp trong `uninstall_autorun.bat`, tự động đồng bộ script vào `USB_Log/` khi chạy `build.bat`.

---

## [1.2.0] - 2026-10-12

### 🚀 Tính năng mới (Added)
- **Kiến trúc Win32 Event-Driven 100%:** Sử dụng trực tiếp `kernel32.ReadDirectoryChangesW` thay thế hoàn toàn vòng lặp polling `os.walk`. Mức tiêu hao CPU về đúng **0.0%**, không đọc/ghi đĩa liên tục, không gây nóng máy.
- **Hỗ trợ giám sát Container VeraCrypt:** Tự động phát hiện khi file container (ví dụ `Private.hc`) được mở khóa thành ổ ảo (ví dụ `Z:\`), ghi nhận sự kiện Mount/Unmount, tự động vẽ thêm nhánh cây thư mục của VeraCrypt vào `root.txt` và ghi log chi tiết mọi thao tác file bên trong vùng mã hóa.
- **Bộ công cụ Gỡ cài đặt (Uninstall):** Thêm file `uninstall_autorun.bat` và `uninstall_autorun_pc.ps1` cho phép gỡ bỏ hoàn toàn Scheduled Task khỏi hệ thống Windows chỉ bằng 1 cú nhấp đúp.
- **Cơ chế Single-Instance Named Mutex:** Đảm bảo chỉ có duy nhất 1 tiến trình giám sát chạy trên mỗi ổ USB, ngăn ngừa việc click chuột nhiều lần gây xung đột ghi file log.
- **Kích hoạt tức thì khi cài đặt:** Cải tiến `setup_autorun.bat` để vừa đăng ký Task Scheduler, vừa tự động bật ngầm ứng dụng ngay tại chỗ cho phiên hiện tại.
- **Nhận diện Di chuyển file thông minh (Smart Move Pairing on FAT32):** Tự động nhận diện thao tác Cut-Paste (`Ctrl + X` & `Ctrl + V`) trên phân vùng FAT32, ghép đôi sự kiện `Delete` ở thư mục nguồn và `In` ở thư mục đích thành 1 sự kiện `Move` duy nhất (`Move FolderA/file to FolderB/`).
- **Cơ chế Nhịp tim & Hồi cứu phiên khi rút USB (Heartbeat & Session Auto-Recovery):** Chạy luồng Heartbeat định kỳ mỗi 10 giây ghi lại mốc hoạt động gần nhất vào `state.json`. Khi USB bị rút đột ngột khỏi máy, thời gian rút `plug_out` và thời lượng phiên `duration_seconds` vẫn được bảo toàn chuẩn xác, không còn bị giá trị `null`. Tự động chốt lại các phiên dở dang khi cắm USB lần tiếp theo.
- **Trình biên dịch tự động 1-Click:** Thêm `build.bat` giúp lập trình viên tự động đóng gói `usb_monitor.py` thành `USB_Monitor.exe` với PyInstaller.

### 🛠️ Sửa lỗi & Tối ưu (Fixed & Optimized)
- **Sửa lỗi mã hóa Batch & PowerShell:** Chuẩn hóa toàn bộ file `.bat` và `.ps1` sang 100% pure ASCII không dấu, triệt tiêu hoàn toàn các lỗi `cmd.exe` (`'và' is not recognized...`) và lỗi PowerShell (`TerminatorExpectedAtEndOfString`).
- **Khắc phục lỗi Access Violation 64-bit:** Khai báo đầy đủ chữ ký 64-bit Win32 API (`argtypes` & `restype`) và cơ chế bounded memory buffer cho Clipboard `CF_HDROP`, ngăn ngừa lỗi crash `0xc0000005` trong `_ctypes.pyd`.
- **Định vị đường dẫn gốc chuẩn xác:** Sửa lỗi PyInstaller onefile khiến ứng dụng nhận diện nhầm ổ `C:\`, đảm bảo ứng dụng luôn gắn chặt vào ổ đĩa USB thực tế.
- **Khử trùng lặp sự kiện:** Tự động loại bỏ sự kiện `Modify` thừa ngay sau khi một file mới vừa được thêm (`In`/`Add`).

---

## [1.1.0] - 2026-10-11

### 🚀 Tính năng mới
- **Bộ đệm thông minh (Smart Debounce & Batching):** Gom nhóm sự kiện với cửa sổ 1.5 giây và ngưỡng 8 file. Khi người dùng copy hàng loạt file (ảnh, nhạc, tài liệu), hệ thống tự động gộp thành 1 dòng tóm tắt thay vì tràn ngập log.
- **Cây thư mục Folder-Only (`root.txt`):** Tạo sơ đồ cây thư mục trực quan, chỉ liệt kê folder (kết thúc bằng `/`), bỏ qua file rác và thư mục hệ thống.

---

## [1.0.0] - 2026-10-10

### 🚀 Phát hành ban đầu
- Theo dõi các thao tác file: Thêm vào (`In`), Copy ra ngoài máy (`Out`), Tạo mới (`Add`), Di chuyển (`Move`), Xóa (`Delete`).
- Đếm số lần cắm USB và ghi nhận thời lượng phiên làm việc trong `.usb_data/state.json`.
- Định dạng xuất đa dạng: Text (`log_history.txt`) và Markdown (`log_history.md`).
