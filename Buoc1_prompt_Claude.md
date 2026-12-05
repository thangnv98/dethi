# Prompt Bước 1 – Claude thu thập bài đăng đề thi trên Facebook

**Lịch chạy:** mỗi ngày lúc **8h30**, dưới dạng *tác vụ định kỳ* của Claude. Máy tính phải bật và app Claude phải mở.
**Chuẩn bị:** trong **trình duyệt tích hợp** của app Claude, đăng nhập sẵn tài khoản Facebook dùng để sưu tầm và tài khoản Google có quyền sửa sheet.
Thay `<LINK_GOOGLE_SHEET>` bằng link sheet thật trước khi dùng.

> **Lần chạy đầu tiên** sẽ quét lùi 3 tháng nên rất nhiều bài. Prompt giới hạn **150 bài mỗi buổi sáng**; nhóm nào chưa quét xong sẽ được làm tiếp vào sáng hôm sau. Thường mất vài ngày đầu mới quét hết, sau đó mỗi sáng chỉ còn bài mới trong 24 giờ.

---

Dùng trình duyệt tích hợp để sưu tầm bài đăng đề thi mới trên Facebook cho Loigiaihay.

**Sheet làm việc:** <LINK_GOOGLE_SHEET>
- Tab "Nguồn": danh sách nhóm/trang cần quét. Cột B là link; cột E "Lần quét gần nhất" là mốc thời gian của lần quét xong gần nhất.
- Tab "Đề thi": nơi ghi kết quả. Cột A–E do bạn điền; KHÔNG sửa các cột khác.

**Việc đầu tiên – lấy lại ảnh hết hạn:** trong tab "Đề thi", với mỗi dòng có cột E = `Lấy lại ảnh`: mở link bài ở cột C, lấy lại địa chỉ ảnh kích thước đầy đủ của tất cả ảnh (như bước 5 bên dưới), ghi đè vào cột D, rồi đổi cột E thành `Mới`. Nếu bài đã bị xoá thì ghi cột E = `Loại – bài đã xoá`.

**Ghi nhớ thời điểm bắt đầu chạy** (gọi là THỜI_ĐIỂM_BẮT_ĐẦU, dạng dd/mm/yyyy HH:MM).

**Xử lý lần lượt từng nhóm/trang trong tab "Nguồn", từ trên xuống:**
1. Xác định **mốc**:
   - Nếu cột E có giá trị → mốc = giá trị đó.
   - Nếu cột E trống (chưa quét bao giờ) → mốc = **3 tháng trước** ngày hôm nay.
2. Mở link. Với nhóm, thêm `?sorting_setting=CHRONOLOGICAL` vào cuối link để xem bài mới nhất trước. Bỏ qua bài ghim ở đầu nếu nó cũ hơn mốc.
3. Cuộn xuống, xem **mọi bài đăng sau mốc**; dừng khi gặp liên tiếp vài bài cũ hơn mốc. Khi thời gian đăng hiển thị không rõ (ví dụ "2 tuần"), di chuột vào thời gian để xem ngày giờ chính xác.
4. Chọn những bài có **ảnh chụp đề thi / đề kiểm tra** (có thể kèm đáp án). Bỏ qua bài chỉ có chữ, bài quảng cáo, bài hỏi đáp, bài chỉ có link tải ngoài.
   - Chỉ lọc sơ bộ: thấy rõ là đề tự soạn ("đề ôn tập", "đề luyện", tên trung tâm, tên cá nhân giáo viên) thì bỏ qua. Không chắc thì vẫn lấy – n8n sẽ phân loại kỹ.
5. Với mỗi bài được chọn:
   - Lấy **link cố định của bài** (bấm vào thời gian đăng để có link dạng `.../posts/...` hoặc `.../permalink/...`).
   - Nếu link bài đã có trong cột C của tab "Đề thi" thì bỏ qua.
   - Mở **từng ảnh** ở chế độ xem ảnh lớn, lấy địa chỉ ảnh kích thước đầy đủ (bắt đầu bằng `https://scontent...`). Lấy đủ tất cả ảnh theo đúng thứ tự, kể cả ảnh ẩn sau "+N".
6. Ghi mỗi bài thành **một dòng mới** ở cuối tab "Đề thi":
   - A: ngày hôm nay (dd/mm/yyyy)
   - B: tên nhóm/trang
   - C: link bài
   - D: các link ảnh, **cách nhau bằng một dấu cách**, trong cùng một ô
   - E: `Mới`
   Nên ghi ngay sau mỗi vài bài, không dồn đến cuối.
7. **Chỉ khi đã quét hết các bài sau mốc của nhóm này**, ghi THỜI_ĐIỂM_BẮT_ĐẦU vào cột E của nhóm đó trong tab "Nguồn". Nếu phải dừng giữa chừng thì KHÔNG cập nhật cột E của nhóm đang dở (lần sau sẽ quét lại từ mốc cũ; bài đã ghi sẽ tự bị bỏ qua nhờ bước kiểm tra link).

**Giới hạn và quy tắc bắt buộc:**
- Tối đa **150 bài được ghi** mỗi lần chạy. Khi đạt giới hạn, làm xong nhóm đang dở nếu chỉ còn ít bài, nếu không thì dừng theo quy tắc ở bước 7.
- Chỉ đọc và sao chép link. **Không** like, bình luận, chia sẻ, nhắn tin, tham gia nhóm, hay bấm vào quảng cáo.
- Không thu thập thông tin cá nhân của thành viên ngoài link bài và ảnh đề.
- Đi chậm như người dùng bình thường.
- Gặp checkpoint, yêu cầu xác minh, CAPTCHA, hoặc bị đăng xuất: **dừng ngay** và báo lại, không tự xử lý.
- Phải xong trước **13h00** (n8n bắt đầu xử lý lúc 13h30). Đến 13h00 mà chưa xong thì dừng theo quy tắc ở bước 7.

**Khi xong, báo lại ngắn gọn:** số nhóm đã quét xong, số bài đã ghi, nhóm nào còn dở / lỗi / không truy cập được.
