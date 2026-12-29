from application.consumer.core.facade.model.infrastructure.repository.DB import PostgresDB

class authDB(PostgresDB):
    def __init__(self, timeout=30, max_retries=5):
        super().__init__(timeout, max_retries)

    def fetch_user(self, p_email_i, p_admin_flag_i=None):
        query = 'SELECT * FROM account_api_dbo.aip_fetch_user(%s, %s);'

        # Never print the raw row - it contains the password hash, and stdout
        # ends up in CloudWatch once deployed.
        params = (p_email_i, p_admin_flag_i)
        result = self.fetch_proc(query, params)
        if isinstance(result, list) and result:
            return result[0] # First row
        else:
            return None

    def insert_user_account_payment(self, user_pmt_type):
        query = 'CALL account_api_dbo.aip_add_user_payment(%s, %s, %s, %s, %s, %s, %s, %s);'
        params = (user_pmt_type.account_id,
                  user_pmt_type.card_id,
                  user_pmt_type.card_nbr,
                  user_pmt_type.card_name,
                  user_pmt_type.card_provider,
                  user_pmt_type.security_cd,
                  user_pmt_type.exp_date,
                  user_pmt_type.active_ind)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o

    def update_active_payment(self, account_id, card_id):
        query = 'CALL account_api_dbo.aip_update_active_payment'
        params = (account_id, card_id)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o

    def update_user_info(self, user_type): # omitting email from update
        query = 'CALL account_api_dbo.aip_update_user_info(%s, %s, %s, %s, %s, %s, %s, %s, %s);'
        params = (user_type.email,
                  user_type.user_password,
                  user_type.first_name,
                  user_type.last_name,
                  user_type.user_name,
                  user_type.bio,
                  user_type.notifications,
                  user_type.phone_nbr,
                  # None, not 'N': the proc COALESCEs this, so None keeps the
                  # existing flag. Passing 'N' silently demoted any admin who
                  # saved their profile. Admin changes don't belong on this path.
                  None)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o

    def store_new_user(self, user_type):
        query = 'CALL account_api_dbo.aip_store_new_user(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);'
        params = (user_type.first_name,
                  user_type.last_name,
                  user_type.user_name,
                  user_type.email,
                  user_type.user_password,
                  user_type.bio,
                  user_type.account_id,
                  user_type.notifications,
                  user_type.phone_nbr,
                  user_type.admin_flag)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o

    def upsert_user_address(self, user_addr_type):
        query = 'CALL account_api_dbo.aip_upsert_user_address(%s, %s, %s, %s, %s, %s, %s);'
        params = (user_addr_type.account_id,
                  user_addr_type.user_address,
                  user_addr_type.city,
                  user_addr_type.state_cd,
                  user_addr_type.zip_cd,
                  user_addr_type.country,
                  user_addr_type.active_ind)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o
    
    def fetch_user_reset_code(self, p_email_i, p_timestamp_i):
        # aip_fetch_reset_code returns only the newest code row for the email
        # that is still valid at p_timestamp_i (naive UTC), or nothing.
        query = 'SELECT * FROM account_api_dbo.aip_fetch_reset_code(%s, %s);'
        params = (p_email_i, p_timestamp_i)

        result = self.fetch_proc(query, params)
        if isinstance(result, list) and result:
            return result[0] # (email, reset_code, insert_ts, expiry_ts)
        else:
            return None

    def store_user_reset_code(self, user_reset_code_type):
        query = 'CALL account_api_dbo.aip_store_user_reset_code(%s, %s, %s, %s);'
        params = (user_reset_code_type.email,
                  user_reset_code_type.reset_code,
                  user_reset_code_type.insert_ts,
                  user_reset_code_type.expiry_ts)

        p_return_cd_o = self.store_proc(query, params)

        return p_return_cd_o
