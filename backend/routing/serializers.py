from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    origin = serializers.ListField(
        child=serializers.FloatField(),
        min_length=2,
        max_length=2,
    )

    destination = serializers.ListField(
        child=serializers.FloatField(),
        min_length=2,
        max_length=2,
    )

    departure_time = serializers.DateTimeField()

    load_weight_lb = serializers.FloatField(min_value=0)

    checkpoint_interval_miles = serializers.ChoiceField(
        choices=[10, 25, 50],
        default=25,
    )

    def validate_origin(self, value):
        longitude, latitude = value

        if not -180 <= longitude <= 180:
            raise serializers.ValidationError(
                "Origin longitude must be between -180 and 180."
            )

        if not -90 <= latitude <= 90:
            raise serializers.ValidationError(
                "Origin latitude must be between -90 and 90."
            )

        return value

    def validate_destination(self, value):
        longitude, latitude = value

        if not -180 <= longitude <= 180:
            raise serializers.ValidationError(
                "Destination longitude must be between -180 and 180."
            )

        if not -90 <= latitude <= 90:
            raise serializers.ValidationError(
                "Destination latitude must be between -90 and 90."
            )

        return value
