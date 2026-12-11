# Krishna — Ứng dụng Desktop Chatbot AI Offline Tiếng Việt (Arjuna & Krishna)

Toàn bộ mã nguồn, môi trường Python, Electron Desktop, bộ máy AI GPU Vulkan, trọng số LLM/STT/TTS, cơ sở dữ liệu ký ức và tài nguyên VRM/giọng nói đều nằm gọn trong **`D:\Krishna`** và chạy **100% offline không cần internet**.

## Thành phần AI đã cài sẵn trong `D:\Krishna`
- **LLM (Bộ não tiếng Việt trên RTX 3050 Vulkan1):** `D:\Krishna\tools\llama\llama-server.exe` + `D:\Krishna\models\gguf\qwen2.5-3b-instruct-q4_k_m.gguf` (~1.95 GB, phản hồi ~1.7–2.2s/lượt). *(Hỗ trợ thêm cả Ollama nếu bạn muốn dùng thêm sau này).*
- **STT (Nghe tiếng Việt trên CPU):** `Faster-Whisper small` (int8) lưu tại `D:\Krishna\models\hf\whisper`.
- **TTS (Giọng Bắc nữ 48 kHz trên CPU):** `VieNeu-TTS v3 Turbo ONNX` lưu tại `D:\Krishna\models\hf\hub`, nhân bản giọng từ 6 file mẫu `Bao Yen` trong `D:\Krishna\data\voice`.
- **3D Avatar VRM (Tùy chọn):** 10 model `.vrm` mẫu trong `D:\Krishna\data\vrm` + nút nhập file `.vrm` từ máy và nút bật/tắt 3D 1-click.

## Bảo mật
- Chỉ lắng nghe `127.0.0.1` (`8765` cho Backend, `11435` cho `llama-server`).
- Token ngẫu nhiên 256-bit sinh mới mỗi phiên để xác thực toàn bộ REST & WebSocket.
- Electron bật `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, Content-Security-Policy chặn mọi kết nối ra internet.
- Kiểm tra file `.vrm` upload: đúng đuôi `.vrm`, ≤ 100 MB, xác thực header nhị phân `glTF`, lọc ký tự tên file chống path traversal.

## Cách mở ứng dụng
Nháy đúp file **`D:\Krishna\Start-Krishna.bat`**.
Electron sẽ tự động bật `llama-server` (RTX 3050 GPU), bật Backend Python và mở cửa sổ **Krishna**. Khi đóng cửa sổ, mọi tiến trình nền tự động tắt sạch.
