import csv
import os

# Đường dẫn đến tệp dữ liệu
input_file = 'workspace/data/shipments.csv'
output_file = 'workspace/out/fees.csv'

# Mở tệp dữ liệu và đọc nội dung
with open(input_file, 'r', encoding='utf-8') as csvfile:
    csv_reader = csv.DictReader(csvfile)
    fields = ['ma_van_don', 'khach_hang', 'tuyen', 'can_nang_kg', 'khoang_cach_km']
    # Ghi tiêu đề vào tệp đầu ra
    with open(output_file, 'w', encoding='utf-8', newline='') as csvfile:
        csv_writer = csv.writer(csvfile)
        csv_writer.writerow(['ma_van_don', 'khach_hang', 'tuyen', 'can_nang_kg', 'khoang_cach_km', 'phí'])
        # Duyệt qua từng dòng dữ liệu
        for row in csv_reader:
            # Tính phí vận chuyển
            phi = 15000 + 2000 * int(row['can_nang_kg']) + 300 * int(row['khoang_cach_km'])
            # Ghi dữ liệu vào tệp đầu ra
            csv_writer.writerow([row['ma_van_don'], row['khach_hang'], row['tuyen'], row['can_nang_kg'], row['khoang_cach_km'], phi])