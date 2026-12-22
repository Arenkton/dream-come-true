from rest_framework import serializers


class BranchSearchSerializer(serializers.Serializer):
    search = serializers.CharField(
        min_length=2,
        max_length=100,
        trim_whitespace=True,
        help_text="City, branch number or street name.",
    )


class BranchSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    cityId = serializers.IntegerField()
    number = serializers.CharField()
    city = serializers.CharField()
    region = serializers.CharField()
    address = serializers.CharField()
    label = serializers.CharField()
