from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Q
from django.utils import timezone

from dream.models import Dream, MonobankJar
from dream.services.fundraising import sync_monobank_jar
from dream.services.monobank import MonobankError


class Command(BaseCommand):
    help = "Synchronize active monobank fundraising jars"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Ignore the synchronization interval",
        )
        parser.add_argument(
            "--jar-id",
            type=int,
            help="Synchronize a specific MonobankJar by database ID",
        )

    def handle(self, *args, **options):
        force = options["force"]
        jar_id = options["jar_id"]

        jars = MonobankJar.objects.filter(
            dream__status=Dream.Status.PUBLISHED,
            dream__deleted_at__isnull=True,
            dream__fulfillment_method=(
                Dream.FulfillmentMethod.MONOBANK
            ),
            is_closed=False,
            total_collected__lt=F("goal"),
        ).order_by("pk")

        if jar_id is not None:
            jars = jars.filter(pk=jar_id)

        if not force:
            sync_threshold = timezone.now() - timedelta(minutes=5)

            jars = jars.filter(
                Q(last_synced_at__isnull=True)
                | Q(last_synced_at__lte=sync_threshold)
            )

        successful = 0
        failed = 0

        self.stdout.write("Starting monobank synchronization...")

        for jar in jars.iterator(chunk_size=100):
            try:
                updated_jar = sync_monobank_jar(jar=jar)

            except MonobankError as exc:
                failed += 1

                self.stderr.write(
                    self.style.ERROR(
                        f"Jar {jar.pk}: {exc}"
                    )
                )
                continue

            successful += 1

            self.stdout.write(
                self.style.SUCCESS(
                    f"Jar {updated_jar.pk} synchronized. "
                    f"Progress: {updated_jar.progress_percentage}%"
                )
            )

        self.stdout.write(
            f"Completed. Successful: {successful}. "
            f"Failed: {failed}."
        )

        if failed:
            raise CommandError(
                f"Failed to synchronize {failed} jars."
            )
