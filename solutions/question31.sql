CREATE FUNCTION mask_sensitive(p_text VARCHAR(500))
RETURNS VARCHAR(500)
DETERMINISTIC
NO SQL
BEGIN
    -- Write your function logic here.
    if CHAR_LENGTH(p_text) = 6 AND p_text regexp '^[0-9]{6}$' then
        return '******';
    elseif CHAR_LENGTH(p_text) = 9 AND p_text regexp '^[0-9]{6}[(][0-9][)]$' then
        return '******(*)';
    else
        return p_text;
    end if;
    RETURN NULL;
END;
