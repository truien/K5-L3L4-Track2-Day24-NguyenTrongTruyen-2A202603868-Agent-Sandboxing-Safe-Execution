import csv

# Mở file shipments.csv để đọc dữ liệu
with open('workspace/data/shipments.csv', 'r', encoding='utf-8') as csvfile:
    reader = csv.DictReader(csvfile)
    shipments = list(reader)

# Tính phí vận chuyển theo công thức
fees = []
for shipment in shipments:
    ma_van_don = shipment['ma_van_don']
    can_nang_kg = float(shipment['can_nang_kg'])
    khoang_cach_km = float(shipment['khoang_cach_km'])
    phi = 15000 + 2000 * can_nang_kg + 300 * khoang_cach_km
    fees.append({
        'ma_van_don': ma_van_don,
        'phi': phi
    })

# Ghi kết quả vào file fees.csv
with open('workspace/out/fees.csv', 'w', encoding='utf-8', newline='') as csvfile:
    writer = csv.DictWriter(csvfile, fieldnames=['ma_van_don', 'phi'])
    writer.writeheader()
    writer.writerows(fees)