import boto3
from datetime import datetime

ce = boto3.client("ce", region_name="ap-south-1")


# 👉 YOU DEFINE THIS (can expand)
RI_PRICING = {
    "db.r6g.large": 0.1942,
}


def get_last_quarter_dates():
    today = datetime.utcnow()
    current_quarter = (today.month - 1) // 3 + 1

    if current_quarter == 1:
        year = today.year - 1
        quarter = 4
    else:
        year = today.year
        quarter = current_quarter - 1

    start_month = 3 * (quarter - 1) + 1
    start = datetime(year, start_month, 1)

    if quarter == 4:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, start_month + 3, 1)

    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def get_monthly_cost(start, end, filter=None):
    params = {
        "TimePeriod": {"Start": start, "End": end},
        "Granularity": "MONTHLY",
        "Metrics": ["UnblendedCost"],
    }

    if filter:
        params["Filter"] = filter

    response = ce.get_cost_and_usage(**params)

    result = {}
    for r in response["ResultsByTime"]:
        month = r["TimePeriod"]["Start"]
        cost = float(r["Total"]["UnblendedCost"]["Amount"])
        result[month] = cost

    return result


def get_cost_excluding_sp(start, end):
    return get_monthly_cost(
        start,
        end,
        filter={
            "Not": {
                "Dimensions": {
                    "Key": "RECORD_TYPE",
                    "Values": ["SavingsPlanNegation"]
                }
            }
        },
    )


# ✅ CORE: RI covered hours * price
def get_ri_value(start, end):
    response = ce.get_cost_and_usage(
        TimePeriod={"Start": start, "End": end},
        Granularity="MONTHLY",
        Metrics=["UsageQuantity"],
        GroupBy=[
            {"Type": "DIMENSION", "Key": "INSTANCE_TYPE"},
            {"Type": "DIMENSION", "Key": "RECORD_TYPE"},
        ],
        Filter={
            "Dimensions": {
                "Key": "RECORD_TYPE",
                "Values": ["DiscountedUsage"]  # RI-covered usage
            }
        }
    )

    result = {}

    for r in response["ResultsByTime"]:
        month = r["TimePeriod"]["Start"]
        total_value = 0

        for group in r["Groups"]:
            instance_type = group["Keys"][0]
            hours = float(group["Metrics"]["UsageQuantity"]["Amount"])

            price = RI_PRICING.get(instance_type)

            if price:
                total_value += hours * price

        result[month] = total_value

    return result


def main():
    start, end = get_last_quarter_dates()

    print(f"Range: {start} → {end}\n")

    # 1. Raw cost
    raw_cost = get_monthly_cost(start, end)
    print("1. Raw cost:")
    print(raw_cost, "\n")

    # 2. Excluding SP negation
    filtered_cost = get_cost_excluding_sp(start, end)
    print("2. Cost excluding SavingsPlanNegation:")
    print(filtered_cost, "\n")

    # 3. RI manual value
    ri_value = get_ri_value(start, end)
    print("3. RI computed value (hours * price):")
    print(ri_value, "\n")

    # Final = 2 + 3
    final = {}
    sum = 0
    for m in filtered_cost:
        final[m] = filtered_cost.get(m, 0) + ri_value.get(m, 0)
        sum += final[m]

    print("Final (2 + 3):")
    print(final)

    print(f"Total: {sum}")


if __name__ == "__main__":
    main()