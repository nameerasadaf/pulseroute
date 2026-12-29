"""
Exports and registers all 55 PULSEROUTE SQLAlchemy 2.x ORM models:
- 28 ACTIVE-CORE models (Phase 2.2B)
- 27 FUTURE schema-foundation models (Phase 2.2C)

Importing this package performs zero database connections or remote operations.
"""

from app.models.region import Region
from app.models.auth import RateLimitBucket, User, UserRoleAssignment, UserSession
from app.models.identity_ext import ExternalIdentityLink, UserPreference
from app.models.patient import EmergencyContact, PatientProfile
from app.models.hospital import (
    Hospital,
    HospitalCapacitySnapshot,
    HospitalDepartment,
    HospitalResource,
    SavedHospital,
)
from app.models.staff import StaffProfile
from app.models.scheduling import AppointmentSlot, DoctorSchedule, VideoSession
from app.models.care import (
    Appointment,
    Consultation,
    MedicalDocument,
    Prescription,
    PrescriptionItem,
)
from app.models.clinical_ext import DischargePlan, FeedbackEntry
from app.models.emergency import (
    EmergencyRequest,
    EmergencyRouteEstimate,
    EmergencyStatusEvent,
)
from app.models.ambulance import (
    AmbulanceDispatch,
    AmbulanceLocationPing,
    AmbulanceUnit,
)
from app.models.ambulance_ext import (
    AmbulanceOperator,
    AmbulanceTariffRule,
    ScheduledAmbulanceBooking,
)
from app.models.family import FamilyCircle, FamilyMembership, FamilyPermission
from app.models.messaging import NotificationDelivery, WhatsappBinding
from app.models.pharmacy_lab import (
    LabOrder,
    LabReport,
    Laboratory,
    Pharmacy,
    PharmacyOrder,
)
from app.models.affordability import (
    CostEstimate,
    InsurancePolicy,
    PreauthRequest,
    SchemePackage,
)
from app.models.handover_sync import (
    ErHandoverPacket,
    OfflineSyncEvent,
    QrToken,
)
from app.models.governance import (
    AuditLog,
    ConsentRecord,
    IntegrationConnection,
    Notification,
)
from app.models.batch04_05 import (
    BloodRequest,
    DietLog,
    DietPlan,
    MedicationReminder,
    RecoveryCheckin,
)

ACTIVE_CORE_MODELS = (
    Region,
    User,
    UserRoleAssignment,
    UserSession,
    RateLimitBucket,
    PatientProfile,
    EmergencyContact,
    Hospital,
    HospitalDepartment,
    HospitalResource,
    HospitalCapacitySnapshot,
    SavedHospital,
    StaffProfile,
    Consultation,
    Appointment,
    EmergencyRequest,
    EmergencyStatusEvent,
    EmergencyRouteEstimate,
    AmbulanceUnit,
    AmbulanceDispatch,
    AmbulanceLocationPing,
    Prescription,
    PrescriptionItem,
    MedicalDocument,
    ConsentRecord,
    Notification,
    AuditLog,
    IntegrationConnection,
)

FUTURE_MODELS = (
    UserPreference,
    ExternalIdentityLink,
    DoctorSchedule,
    AppointmentSlot,
    VideoSession,
    AmbulanceOperator,
    AmbulanceTariffRule,
    ScheduledAmbulanceBooking,
    DischargePlan,
    FeedbackEntry,
    FamilyCircle,
    FamilyMembership,
    FamilyPermission,
    WhatsappBinding,
    NotificationDelivery,
    Pharmacy,
    PharmacyOrder,
    Laboratory,
    LabOrder,
    LabReport,
    SchemePackage,
    InsurancePolicy,
    CostEstimate,
    PreauthRequest,
    QrToken,
    ErHandoverPacket,
    OfflineSyncEvent,
)

ALL_MODELS = ACTIVE_CORE_MODELS + FUTURE_MODELS

EXTENDED_ACTIVE_MODELS = (
    MedicationReminder,
    RecoveryCheckin,
    BloodRequest,
    DietPlan,
    DietLog,
)

__all__ = (
    [cls.__name__ for cls in ALL_MODELS + EXTENDED_ACTIVE_MODELS]
    + ["ACTIVE_CORE_MODELS", "FUTURE_MODELS", "EXTENDED_ACTIVE_MODELS", "ALL_MODELS"]
)
