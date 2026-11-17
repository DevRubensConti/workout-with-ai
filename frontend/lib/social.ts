export interface ProfileHeader {
  user_id: string;
  username: string;
  display_name: string;
  is_private: boolean;
}

export interface SocialProfile extends ProfileHeader {
  bio: string | null;
}

export type FriendshipStatus = 'none' | 'incoming' | 'outgoing' | 'friends';
export type FriendshipKind = 'friends' | 'incoming' | 'outgoing';

export interface Member extends ProfileHeader {
  friendship_status: FriendshipStatus;
  friendship_id: string | null;
}

export interface MemberProfile extends Member {
  bio: string | null;
  is_self: boolean;
  can_view_content: boolean;
  friend_count: number;
  published_plan_count: number | null;
}

export interface Friendship {
  id: string;
  member: ProfileHeader;
  status: 'pending' | 'accepted';
  direction: 'incoming' | 'outgoing';
  created_at: string;
  accepted_at: string | null;
}

export interface MemberPage {
  items: Member[];
  total: number;
}

export interface FriendshipPage {
  items: Friendship[];
  total: number;
}
