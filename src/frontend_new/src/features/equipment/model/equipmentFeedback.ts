import { ApiError } from '@/api/errors'
import { storageFailure } from '@/runtime/feedback'

// Only use for reads and known rejections. Unknown writes must keep their verification flow.
export function equipmentFailure(error: unknown) {
  if (!(error instanceof ApiError)) return
  if (error.status === 403) return 'accessDenied'
  if (error.status === 404) return 'draftDeleted'
  switch (error.code) {
    case 'TARGET_INSTANCE_MISMATCH': return 'identityChanged'
    case 'STORAGE_NOT_OPEN': return 'storeClosed'
    case 'REVISION_CONFLICT': return 'draftConflict'
    case 'EQUIPMENT_CONFLICT':
      switch (error.details?.reason) {
        case 'name_taken': return 'duplicateName'
        case 'type_locked': return 'typeLocked'
        case 'inactive_member': return 'inactiveMember'
        case 'confirmation_invalid': return 'confirmationExpired'
        case 'in_use': return 'usageChanged'
      }
  }
  return storageFailure(error, 'rejected')
}
