from rest_framework import serializers


class TipInput(serializers.Serializer):
    amount = serializers.IntegerField(min_value=1, max_value=999_999_999_999)
    note = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )
