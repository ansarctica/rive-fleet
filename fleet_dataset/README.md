# Fleet dataset – Abidjan, 1–21 February 2027

This is a synthetic dataset for the practical assessment. The people, phone numbers and transactions are invented, but the data is as messy as real operations data.

The fleet runs 21 vehicles on Yango in Abidjan. Data was exported on **Monday 22 February 2027 at 08:00**.

## Files

| File | What it contains |
| --- | --- |
| `drivers.csv` | Driver register: phone numbers, Yango ID, current vehicle, contract dates, balance carried over from January |
| `vehicles.csv` | Vehicles, category and daily rate |
| `vehicle_assignments.csv` | Which driver had which vehicle, and when |
| `wave_business_transactions.csv` | Export of the company's Wave Business account |
| `whatsapp_ops_group_export.txt` | Export of the operations WhatsApp group. The office reports cash payments here |
| `downtime_log.csv` | Log of days when vehicles were off the road, kept by the ops team (in French) |
| `yango_daily_earnings.csv` | Trips and earnings per driver per day, exported from Yango |

## Fleet rules

1. Each driver pays a fixed daily amount (*versement*) for every day from Monday to Saturday. There is no payment on Sundays.
2. The daily amount depends on the vehicle category: Economy 11 000 XOF, Comfort 14 000 XOF.
3. Drivers pay to the company's Wave Business account and should put their driver code (for example `LBP-07`) in the payment message. They can also pay cash at the Yopougon office.
4. A driver is credited with the full amount they send. Wave fees are a company cost.
5. New drivers pay a security deposit (*caution*) of 100 000 XOF before starting. The deposit is tracked separately and does not count towards daily payments.
6. Payment is waived for full days when the vehicle could not work for reasons outside the driver's control, such as a breakdown, scheduled maintenance or a problem caused by the company. Payment is still due if the driver is responsible (for example an accident where the driver is at fault) or does not work for personal reasons.
7. Payments are applied to the oldest unpaid amount first.
8. When a driver leaves, nothing more is due after their last working day. Payments they make later reduce their remaining debt.
9. `opening_balance_xof_2027_01_31` is each driver's balance at the end of January. A positive number means the driver owes the company; a negative number means the driver has credit.

## Balance definition

Balance at report time = opening balance + amounts due for 1–21 February − payments received up to 22 February 2027 08:00.

Positive means the driver owes money. Days behind = balance ÷ daily amount.
